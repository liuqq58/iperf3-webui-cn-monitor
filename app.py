import re
import socket
import subprocess
import threading
import time
import yaml
import requests
import os

from flask import Flask, Response, jsonify, render_template, request

app = Flask(__name__)

# iperf3 引擎路径：可用环境变量 IPERF3_BIN 覆盖（升级/切换版本用，详见 README「版本兼容性」）
IPERF3_BIN = os.environ.get("IPERF3_BIN", "iperf3")
bandwidth_pattern = r"(\d+\.\d+|\d+) (K|M|G)?bits/sec"
SUM_pattern = r"\[\s*SUM\s*\]"
bandwidth_values = []
SUM_values = []

output_lines = []
streams = 0
selected_unit = "Mbps"

def convert_bandwidth(value, target_unit="Gbps"):
    print(value)
    """
    Args:
        value (str): The input bandwidth value (e.g., "2.7 Gbps", "2 Mbps").
        target_unit (str): The target unit ("Gbps", "Mbps", or "Kbps").
    Returns:
        float: The converted bandwidth value in the target unit.
    """
    unit_factors = {
        "bps": 1,
        "Kbps": 1_000,
        "Mbps": 1_000_000,
        "Gbps": 1_000_000_000,
    }
    import re

    pattern = r"(\d+\.?\d*)\s*(K|M|G)?bits/sec"
    match = re.match(pattern, value.strip())

    if not match:
        return 0.0

    number, unit = match.groups()
    number = float(number)
    source_unit = (unit or "") + "bps"
    print("DEBUG unit",source_unit,target_unit,source_unit not in unit_factors,target_unit not in unit_factors)

    if source_unit not in unit_factors or target_unit not in unit_factors:
        return 0.0

    value_in_bits = number * unit_factors[source_unit]

    converted_value = value_in_bits / unit_factors[target_unit]
    print(value, converted_value)
    return float(converted_value)


@app.route("/")
def index():
    with open("env.yaml") as f:
        config = yaml.safe_load(f)
    logos = config.get("logos", [])
    theme = config.get("theme", {})

    default_target = ""
    return render_template(
        "index.html", default_target=default_target, logos=logos, theme=theme
    )

@app.route("/test")
def test():
    with open("env.yaml") as f:
        config = yaml.safe_load(f)
    logos = config.get("logos", [])
    theme = config.get("theme", {})

    default_target = ""
    return render_template(
        "test.html", default_target=default_target, logos=logos, theme=theme
    )

@app.route("/proxy/iperf3-csv")
def proxy_csv():
    url = "https://export.iperf3serverlist.net/maddydev-glitch.csv"
    resp = requests.get(url)
    return Response(resp.content, content_type="text/csv")

# @app.route("/set_unit", methods=["POST"])
# def set_unit():
#     global selected_unit
#     data = request.get_json()

#     if not data or "unit" not in data:
#         return jsonify({"error": "No unit provided"}), 400

#     selected_unit = data["unit"]
#     print(f"Received unit from frontend: {selected_unit}")

#     return jsonify({"status": "success", "selected_unit": selected_unit})


@app.route("/run_iperf", methods=["POST"])
def run_iperf():
    global output_lines, streams, selected_unit
    output_lines = []

    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid input: No JSON provided"}), 400

    protocol = data.get("protocol")
    mode = data.get("mode")
    streams = data.get("streams", 1)
    target = data.get("target", "192.168.1.226")
    bandwidth = data.get("bandwidth", "0")
    port = data.get("port", "5201")
    selected_unit = data.get("units","Mbits")
    print("DEBUG",protocol,mode,streams,target,bandwidth,port,selected_unit)
    if not target:
        return jsonify({"error": "Target is required."}), 400

    if protocol not in ["tcp", "udp"]:
        return jsonify({"error": 'Invalid protocol. Must be "tcp" or "udp".'}), 400

    if streams == "0":
        return jsonify({"error": "Streams must be a positive integer."}), 400

    # Run iperf3 in a separate thread to avoid blocking the main thread
    def start_iperf():
        cmd = [IPERF3_BIN, "-c", target, "-p", str(port), "-P", str(streams)]
        if protocol == "udp":
            cmd.append("-u")
            cmd.append("-b")
            cmd.append(bandwidth)
            cmd.append("-t")
            cmd.append("10")
        if mode == "download":
            cmd.append("-R")
        cmd.append("--forceflush")
        print(cmd)
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        print("started")
        while True:
            output = process.stdout.readline()
            print(">> ", output)
            if output == "" and process.poll() is not None:
                break
            if output:
                output_lines.append(output.strip())
            time.sleep(0.1)
        print("out of loop")
        process.wait()

    # Start the iperf3 process in a background thread
    threading.Thread(target=start_iperf).start()

    return jsonify({"status": "iperf3 started"}), 200


@app.route("/stream_iperf", methods=["GET"])
def stream_iperf():
    def generate_output():
        global output_lines, streams, selected_unit
        print("DEBUG unit:",selected_unit)
        process_done = False  # Track process completion
        if streams == 1:
            while True:
                if not output_lines:
                    if process_done:
                        break
                    time.sleep(0.1)
                    continue

                if output_lines:
                    if "out-of-order" in output_lines[0]:
                        print(f"--- TEST COMPLETED ---\n\n")
                        yield f"data: -1\n\n"
                        process_done = True  # Mark process as done
                        break
                    output_line = output_lines[0]
                    print("debug if: ", output_line)
                    bandwidth_match = re.search(bandwidth_pattern, output_line)
                    if "[SUM]" in output_line and "bits/sec" in output_line:
                        if bandwidth_match:
                            sum_str = bandwidth_match.group(0)
                            sum_g = convert_bandwidth(sum_str, selected_unit)
                            SUM_values.append(sum_g)
                            print("hold on to old value")
                            print(f"data: {sum_g}\n\n")
                            yield f"data: {sum_g}\n\n"
                    else:
                        if bandwidth_match:
                            speed_str = bandwidth_match.group(0)
                            speed_g = convert_bandwidth(speed_str, selected_unit)
                            print(f"data: {speed_g}\n\n")
                            yield f"data: {speed_g}\n\n"
                            bandwidth_values.append(speed_g)
                        elif "iperf Done" in output_line:
                            print(f"--- TEST COMPLETED ---\n\n")
                            yield f"--- TEST COMPLETED ---\n\n"
                            yield f"data: -1\n\n"
                            process_done = True  # Mark process as done
                        elif (
                            "- - -" in output_line
                            or "[ ID] Interval           Transfer" in output_line
                            or "sender" in output_line
                            or not output_line.strip()
                        ):
                            print("hold on to old value")
                            if bandwidth_values:
                                print(f"data: {bandwidth_values[-1]}\n\n")
                                yield f"data: {bandwidth_values[-1]}\n\n"
                        elif process_done:  # Exit the generator when done
                            print(f"--- TEST COMPLETED ---\n\n")
                            yield f"data: -1\n\n"
                            break
                        else:
                            print(f"data: {0}\n\n")
                            yield f"data: {0}\n\n"
                            bandwidth_values.append(0)
                    if output_lines:
                        output_lines.pop(0)

            if SUM_values:
                yield f"data: {SUM_values[-1]}\n\n"

        else:
            while True:
                if not output_lines:
                    if process_done:
                        break
                    time.sleep(0.1)
                    continue

                if output_lines:
                    if "out-of-order" in output_lines[0]:
                        print(f"--- TEST COMPLETED ---\n\n")
                        yield f"data: -1\n\n"
                        process_done = True  # Mark process as done
                        break
                    output_line = output_lines[0]
                    # print("debug else: ", output_line)
                    if "server is busy" in output_line or "unable to send control message" in output_line:
                        print("data: server is busy\n\n")
                        yield f"data: server is busy\n\n"

                    bandwidth_match = re.search(bandwidth_pattern, output_line)
                    if (
                        "[SUM]" in output_line
                        and "bits/sec" in output_line
                        and "sender" not in output_line
                    ):
                        if bandwidth_match:
                            # print(">>: ", output_line)
                            sum_str = bandwidth_match.group(0)
                            sum_g = convert_bandwidth(sum_str, selected_unit)
                            SUM_values.append(sum_g)
                            print(f"data: {sum_g}\n\n")
                            yield f"data: {sum_g}\n\n"
                    elif "iperf Done" in output_line:
                        print(f"--- TEST COMPLETED ---\n\n")
                        yield f"data: -1\n\n"
                        process_done = True  # Mark process as done
                    elif process_done:  # Exit the generator when done
                        break

                    if output_lines:
                        output_lines.pop(0)

            if SUM_values:
                yield f"data: {SUM_values[-1]}\n\n"

    return Response(generate_output(), content_type="text/event-stream")


@app.route("/iperf_version", methods=["GET"])
def iperf_version():
    def get_iperf_version():
        cmd = IPERF3_BIN + " -v | head -n 1"
        process = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=True
        )
        output, _ = process.communicate()
        return output.strip()

    def get_host_name_of_client():
        cmd = "hostname"
        process = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, shell=True
        )
        output, _ = process.communicate()
        return output.strip()

    version = (
        str(get_iperf_version())
        + " · 客户端运行于 NAS 容器: "
        + str(get_host_name_of_client())
    )
    return jsonify({"version": version}), 200


# ================= 持续监测（稳定性测试） =================
import json

monitor_lock = threading.Lock()
monitor_proc = None
monitor_points = []
monitor_running = False
monitor_meta = {}
monitor_error = None
monitor_final = {}


def _parse_monitor_line(line, units, use_sum, protocol):
    """解析每个时间区间的输出行。UDP 区间行只有数据报数，抖动/丢包在结束汇总行。"""
    if "bits/sec" not in line:
        return None
    if "sender" in line or "receiver" in line:
        return None
    if ("[SUM]" in line) != use_sum:
        return None
    m = re.search(r"(\d+\.\d+)-\s*(\d+\.\d+)\s+sec", line)
    if not m:
        return None
    bw = re.search(r"(\d+\.?\d*)\s*([KMG]?)bits/sec", line)
    if not bw:
        return None
    pt = {"t": float(m.group(2)), "speed": convert_bandwidth(bw.group(0), units)}
    rest = line[bw.end():]
    if protocol == "udp":
        dm = re.search(r"^\s+(\d+)\s*$", rest)
        if dm:
            pt["dgrams"] = int(dm.group(1))
    else:
        rm = re.search(r"^\s+(\d+)(\s|$)", rest)
        if rm:
            pt["retr"] = int(rm.group(1))
    return pt


def _parse_final_line(line, units, use_sum):
    """解析结束的 sender/receiver 汇总行（含 UDP 抖动与丢包）。"""
    if "bits/sec" not in line:
        return None
    if ("[SUM]" in line) != use_sum:
        return None
    side = "receiver" if "receiver" in line else ("sender" if "sender" in line else None)
    if side is None:
        return None
    out = {"side": side}
    bw = re.search(r"(\d+\.?\d*)\s*([KMG]?)bits/sec", line)
    if bw:
        out["speed"] = convert_bandwidth(bw.group(0), units)
    jm = re.search(r"(\d+\.?\d*)\s+ms\s+(\d+)/(\d+)\s+\(([\d.]+)%\)", line)
    if jm:
        out["jitter"] = float(jm.group(1))
        out["lost"] = int(jm.group(2))
        out["total"] = int(jm.group(3))
        out["loss"] = float(jm.group(4))
    return out


def _monitor_worker(cmd, units, use_sum, duration, protocol):
    global monitor_proc, monitor_running, monitor_error
    watchdog = None
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
        )
        with monitor_lock:
            monitor_proc = proc

        def _kill_hung():
            global monitor_error
            try:
                if proc.poll() is None:
                    with monitor_lock:
                        if monitor_error is None:
                            monitor_error = "测试超时，已强制停止（目标不可达或 UDP 被阻塞？）"
                    proc.terminate()
            except Exception:
                pass

        watchdog = threading.Timer(duration + 20, _kill_hung)
        watchdog.daemon = True
        watchdog.start()
        for raw in proc.stdout:
            line = raw.strip()
            if not line:
                continue
            pt = _parse_monitor_line(line, units, use_sum, protocol)
            fin = _parse_final_line(line, units, use_sum)
            with monitor_lock:
                if pt:
                    monitor_points.append(pt)
                if fin:
                    monitor_final[fin["side"]] = fin
                low = line.lower()
                if monitor_error is None and (
                    "error" in low or "unable" in low or "busy" in low or "refused" in low
                ):
                    monitor_error = line
        proc.wait()
    except Exception as e:
        with monitor_lock:
            monitor_error = str(e)
    finally:
        if watchdog is not None:
            watchdog.cancel()
        with monitor_lock:
            monitor_running = False
            monitor_proc = None


@app.route("/run_monitor", methods=["POST"])
def run_monitor():
    global monitor_points, monitor_running, monitor_meta, monitor_error, monitor_final
    with monitor_lock:
        if monitor_running:
            return jsonify({"error": "已有监测任务在运行，请先停止"}), 409
    data = request.get_json() or {}
    target = str(data.get("target", "")).strip()
    if not target:
        return jsonify({"error": "请填写目标 IP"}), 400
    port = str(data.get("port", "5201"))
    protocol = data.get("protocol", "tcp")
    mode = data.get("mode", "upload")
    units = data.get("units", "Mbps")
    try:
        streams = max(1, min(int(data.get("streams", 1)), 16))
        duration = max(5, min(int(data.get("duration", 300)), 86400))
        interval = max(1, min(int(data.get("interval", 1)), 60))
    except (TypeError, ValueError):
        return jsonify({"error": "数值参数不合法"}), 400
    bandwidth = str(data.get("bandwidth", "100M")).strip() or "100M"
    cmd = [IPERF3_BIN, "-c", target, "-p", port, "-P", str(streams),
           "-t", str(duration), "-i", str(interval), "--forceflush"]
    if protocol == "udp":
        cmd += ["-u", "-b", bandwidth]
    if mode == "download":
        cmd.append("-R")
    # 预检：先用 TCP 探测目标端口（iperf3 的 UDP 测试也走 TCP 控制连接）。
    # 不通就立即报错，避免页面干等没有任何提示。
    try:
        _s = socket.create_connection((target, int(port)), timeout=3)
        _s.close()
    except Exception as e:
        return jsonify({"error": "无法连接 %s:%s（%s）。请确认目标电脑上正在运行 iperf3 -s，并且防火墙放行了该端口。" % (target, port, e)}), 400
    with monitor_lock:
        monitor_points = []
        monitor_final = {}
        monitor_error = None
        monitor_running = True
        monitor_meta = {
            "target": target, "port": port, "protocol": protocol, "mode": mode,
            "streams": streams, "duration": duration, "interval": interval,
            "units": units, "cmd": " ".join(cmd),
        }
    threading.Thread(target=_monitor_worker, args=(cmd, units, streams > 1, duration, protocol), daemon=True).start()
    return jsonify({"status": "ok", "meta": monitor_meta})


@app.route("/monitor_stream", methods=["GET"])
def monitor_stream():
    def gen():
        idx = 0
        with monitor_lock:
            meta = dict(monitor_meta)
        yield "data: " + json.dumps({"type": "meta", "meta": meta}) + "\n\n"
        while True:
            with monitor_lock:
                pts = monitor_points[idx:]
                running = monitor_running
                err = monitor_error
            if pts:
                idx += len(pts)
                yield "data: " + json.dumps({"type": "points", "points": pts}) + "\n\n"
            if not running:
                yield "data: " + json.dumps({"type": "done", "error": err, "count": idx, "final": dict(monitor_final)}) + "\n\n"
                break
            time.sleep(0.5)
    return Response(gen(), content_type="text/event-stream")


@app.route("/monitor_stop", methods=["POST"])
def monitor_stop():
    with monitor_lock:
        p = monitor_proc
    if p is not None:
        p.terminate()
        try:
            p.wait(timeout=3)
        except Exception:
            p.kill()
    return jsonify({"status": "stopped"})


@app.route("/monitor_status", methods=["GET"])
def monitor_status():
    with monitor_lock:
        return jsonify({
            "running": monitor_running, "count": len(monitor_points),
            "meta": monitor_meta, "error": monitor_error, "final": monitor_final,
        })


@app.route("/client_ip")
def client_ip():
    """Return the LAN IP of the machine browsing this page (as seen by the NAS)."""
    fwd = request.headers.get("X-Forwarded-For", "")
    ip = (fwd.split(",")[0].strip() if fwd else request.remote_addr) or ""
    return jsonify({"ip": ip})


if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "false").lower() in ["true", "1", "t"]
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=debug_mode)
