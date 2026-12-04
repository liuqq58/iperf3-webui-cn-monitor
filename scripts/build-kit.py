#!/usr/bin/env python3
"""重建 Windows 终端套件 static/downloads/iperf3-lan-test-kit.zip。

用法（在仓库根目录）：
    python3 scripts/build-kit.py                 # 从 GitHub 下载 iperf3 Windows 构建
    python3 scripts/build-kit.py --zip 本地.zip  # 使用已下载的 zip（离线）

依赖：Python 3.8+，无需第三方库。下载源：ar51an/iperf3-win-builds（官方 Windows 构建）。
"""
import argparse
import os
import shutil
import tempfile
import urllib.request
import zipfile

VERSION = "3.22.1"
URL = f"https://github.com/ar51an/iperf3-win-builds/releases/download/{VERSION}/iperf-{VERSION}-win64.zip"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DL = os.path.join(ROOT, "static", "downloads")

README = "\ufeff" + f"""iperf3 局域网测速套件
=====================
本文件夹内容：
  iperf3.exe / cygwin1.dll   测速程序（两个文件必须在同一目录，勿分开）
  1-firewall-allow.bat       第1步：双击放行防火墙 5201 端口（弹管理员确认点“是”，只需做一次）
  2-start-server.bat         第2步：双击启动服务端，看到 Server listening on 5201 即就绪
  README.txt                 本说明

使用顺序：
  1. 双击 1-firewall-allow.bat（首次使用做一次即可）
  2. 双击 2-start-server.bat，保持黑色窗口打开
  3. 浏览器打开 NAS 上的测速页（默认 http://NAS_IP:8520），目标 IP 点“填入目标”，选方向/时长后开始测试
  4. 测完关闭服务端窗口即停止

原理：网页的测试引擎跑在 NAS 上；要测本机网卡，本机必须运行服务端，
      网页目标填本机 IP，流量才会真正经过本机网卡。
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", help="本地 iperf-*-win64.zip 路径（离线模式）")
    args = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix="iperf3kit_")
    try:
        src = args.zip
        if not src:
            src = os.path.join(tmp, "win64.zip")
            print("下载", URL)
            urllib.request.urlretrieve(URL, src)
        with zipfile.ZipFile(src) as z:
            z.extractall(tmp)
        # 兼容 zip 内带子目录的情况
        exe = None
        for root, _, files in os.walk(tmp):
            if "iperf3.exe" in files:
                exe = root
                break
        if not exe:
            raise SystemExit("zip 中未找到 iperf3.exe")
        kit = os.path.join(tmp, "kit")
        os.makedirs(kit)
        for n in ("iperf3.exe", "cygwin1.dll"):
            shutil.copy(os.path.join(exe, n), os.path.join(kit, n))
        shutil.copy(os.path.join(DL, "1-firewall-allow.bat"), kit)
        shutil.copy(os.path.join(DL, "2-start-server.bat"), kit)
        with open(os.path.join(kit, "README.txt"), "w", encoding="utf-8") as f:
            f.write(README)
        out = os.path.join(DL, "iperf3-lan-test-kit.zip")
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for n in ("iperf3.exe", "cygwin1.dll", "1-firewall-allow.bat", "2-start-server.bat", "README.txt"):
                z.write(os.path.join(kit, n), n)
        with zipfile.ZipFile(out) as z:
            assert z.testzip() is None
        print("OK", out, os.path.getsize(out), "bytes")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
