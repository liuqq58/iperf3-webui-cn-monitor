// 持续监测面板逻辑（汉化增强版新增）
(function () {
    const $ = (id) => document.getElementById(id);
    let noDataTimer = null, startTs = 0;

    // ---------- 标签页切换 ----------
    function showTab(which) {
        const quick = which === 'quick';
        $('quickPane').style.display = quick ? '' : 'none';
        $('monitorPane').style.display = quick ? 'none' : '';
        $('tabQuick').classList.toggle('active', quick);
        $('tabMonitor').classList.toggle('active', !quick);
        if (!quick) requestAnimationFrame(drawChart);
    }
    $('tabQuick').addEventListener('click', () => showTab('quick'));
    $('tabMonitor').addEventListener('click', () => showTab('monitor'));

    // ---------- 状态 ----------
    let points = [];
    let meta = null;
    let es = null;
    let running = false;
    let proto = 'tcp';
    let dir = 'upload';
    let drawPending = false;
    let progressTimer = null;
    let finalStats = null;

    // ---------- 控件绑定 ----------
    function bindPair(aId, bId, setter) {
        $(aId).addEventListener('click', () => {
            $(aId).classList.add('active'); $(bId).classList.remove('active');
            setter($(aId).dataset.v);
        });
        $(bId).addEventListener('click', () => {
            $(bId).classList.add('active'); $(aId).classList.remove('active');
            setter($(bId).dataset.v);
        });
    }
    bindPair('mTcp', 'mUdp', (v) => {
        proto = v;
        $('mBwField').style.display = v === 'udp' ? '' : 'none';
        // Windows 版 iperf3 服务端已知 bug：UDP 多流必失败（esnet/iperf#1354），强制单流
        const st = $('mStreams');
        if (v === 'udp') { st.value = 1; st.disabled = true; }
        else { st.disabled = false; }
        applyMetricHint();
    });

    // 抖动/丢包率仅 UDP 可测：给出明确占位与说明，而不是空白
    function applyMetricHint() {
        const udp = proto === 'udp';
        if (!finalStats || finalStats.jitter == null) {
            const ph = udp ? (running ? '结束时结算' : '等待测试') : '不适用';
            $('mJitter').textContent = ph;
            $('mLoss').textContent = ph;
        }
        const hint = $('mMetricHint');
        if (hint) hint.textContent = udp
            ? 'UDP 模式：抖动与丢包率在测试结束时由 iperf3 结算。注意：Windows 服务端有官方已知限制，UDP 只支持单流（已自动锁定为 1）；TCP 不受影响可多流。'
            : 'TCP 模式没有抖动/丢包率指标（这两项仅 UDP 可测）；稳定性请看速度波动与重传。要测丢包请切换 UDP。';
    }
    bindPair('mUpload', 'mDownload', (v) => { dir = v; });

    $('mDuration').addEventListener('change', () => {
        $('mDurationCustom').style.display = $('mDuration').value === 'custom' ? '' : 'none';
    });

    // ---------- 统计 ----------
    // 恢复/接管正在运行的监测时，把表单控件同步成实际测试参数
    function syncFromMeta() {
        if (!meta) return;
        proto = meta.protocol === 'udp' ? 'udp' : 'tcp';
        dir = meta.mode === 'download' ? 'download' : 'upload';
        $('mTcp').classList.toggle('active', proto === 'tcp');
        $('mUdp').classList.toggle('active', proto === 'udp');
        $('mUpload').classList.toggle('active', dir === 'upload');
        $('mDownload').classList.toggle('active', dir === 'download');
        $('mBwField').style.display = proto === 'udp' ? '' : 'none';
        const st = $('mStreams');
        st.value = meta.streams || 1;
        st.disabled = proto === 'udp';
        const dur = $('mDuration');
        const opt = [...dur.options].find((o) => o.value === String(meta.duration));
        if (opt) { dur.value = opt.value; $('mDurationCustom').style.display = 'none'; }
        else { dur.value = 'custom'; $('mDurationCustom').style.display = ''; $('mDurationCustom').value = meta.duration; }
        const iv = $('mInterval');
        if ([...iv.options].some((o) => o.value === String(meta.interval))) iv.value = String(meta.interval);
        if (meta.units) $('mUnits').value = meta.units;
        if (meta.target) $('mTarget').value = meta.target;
        if (meta.port) $('mPort').value = meta.port;
        applyMetricHint();
    }

    function unit() { return meta ? meta.units : $('mUnits').value; }

    function fmt(v) {
        if (v == null || isNaN(v)) return '--';
        return (v >= 100 ? v.toFixed(0) : v.toFixed(2)) + ' ' + unit();
    }

    function updateStats() {
        if (!points.length) return;
        let sum = 0, min = Infinity, max = -Infinity, minT = 0;
        let retr = 0;
        for (const p of points) {
            sum += p.speed;
            if (p.speed < min) { min = p.speed; minT = p.t; }
            if (p.speed > max) max = p.speed;
            if (p.retr != null) retr += p.retr;
        }
        const n = points.length;
        $('mCur').textContent = fmt(points[n - 1].speed);
        $('mAvg').textContent = fmt(sum / n);
        $('mMin').textContent = fmt(min);
        $('mMax').textContent = fmt(max);
        if (finalStats && finalStats.jitter != null) {
            $('mJitter').textContent = finalStats.jitter.toFixed(3) + ' ms';
            $('mLoss').textContent = finalStats.loss.toFixed(2) + '% (' + finalStats.lost + '/' + finalStats.total + ')';
        } else {
            const ph = proto === 'udp' ? (running ? '结束时结算' : '--') : '不适用';
            $('mJitter').textContent = ph;
            $('mLoss').textContent = ph;
        }
        $('mChartUnit').textContent = '(' + unit() + ')';
        return { avg: sum / n, min, max, minT, retr, n };
    }

    function resetStats() {
        ['mCur', 'mAvg', 'mMin', 'mMax', 'mJitter', 'mLoss'].forEach((id) => { $(id).textContent = '--'; });
        $('mProgressBar').style.width = '0%';
        $('mProgressText').textContent = '';
    }

    // ---------- 进度 ----------
    function fmtTime(s) {
        s = Math.max(0, Math.round(s));
        const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), ss = s % 60;
        return (h > 0 ? h + ':' : '') + String(m).padStart(2, '0') + ':' + String(ss).padStart(2, '0');
    }

    function tickProgress() {
        if (!meta) return;
        const lastT = points.length ? points[points.length - 1].t : 0;
        const pct = Math.min(100, 100 * lastT / meta.duration);
        $('mProgressBar').style.width = pct + '%';
        if (running && points.length === 0) {
            $('mProgressText').textContent = '正在连接目标，等待数据… 已等待 ' + fmtTime((Date.now() - startTs) / 1000);
        } else {
            $('mProgressText').textContent = '已运行 ' + fmtTime(lastT) + ' / 共 ' + fmtTime(meta.duration) + ' · 剩余约 ' + fmtTime(meta.duration - lastT);
        }
    }

    // ---------- 图表 ----------
    function niceMax(v) {
        if (v <= 0) return 100;
        const mag = Math.pow(10, Math.floor(Math.log10(v)));
        const n = v / mag;
        const step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10;
        return step * mag;
    }

    function drawChart() {
        const c = $('mChart');
        if (!c || c.clientWidth === 0) return;
        const dpr = window.devicePixelRatio || 1;
        const w = c.clientWidth, h = c.clientHeight || 300;
        if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
            c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
        }
        const ctx = c.getContext('2d');
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, w, h);

        const padL = 58, padR = 14, padT = 12, padB = 26;
        const iw = w - padL - padR, ih = h - padT - padB;
        if (iw <= 10 || ih <= 10) return;

        const dur = meta ? meta.duration : 300;
        let lastT = 0, maxSpeed = 0;
        for (const p of points) { if (p.t > lastT) lastT = p.t; if (p.speed > maxSpeed) maxSpeed = p.speed; }
        const xmax = Math.max(dur, lastT);
        const ymax = niceMax(maxSpeed * 1.15 || 100);

        // 网格与坐标
        ctx.font = '11px sans-serif';
        ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
        for (let i = 0; i <= 4; i++) {
            const y = padT + ih * i / 4;
            ctx.strokeStyle = 'rgba(255,255,255,0.08)';
            ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + iw, y); ctx.stroke();
            ctx.fillStyle = 'rgba(255,255,255,0.55)';
            const val = ymax * (1 - i / 4);
            ctx.fillText(val >= 100 ? val.toFixed(0) : val.toFixed(1), padL - 8, y);
        }
        ctx.textAlign = 'center'; ctx.textBaseline = 'top';
        for (let i = 0; i <= 4; i++) {
            const t = xmax * i / 4;
            ctx.fillStyle = 'rgba(255,255,255,0.55)';
            ctx.fillText(fmtTime(t), padL + iw * i / 4, padT + ih + 8);
        }

        if (!points.length) {
            ctx.fillStyle = 'rgba(255,255,255,0.35)';
            ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
            ctx.fillText('等待数据…', padL + iw / 2, padT + ih / 2);
            return;
        }

        const X = (t) => padL + iw * t / xmax;
        const Y = (v) => padT + ih * (1 - Math.min(v, ymax) / ymax);

        // 面积填充
        ctx.beginPath();
        ctx.moveTo(X(points[0].t), Y(points[0].speed));
        for (let i = 1; i < points.length; i++) ctx.lineTo(X(points[i].t), Y(points[i].speed));
        ctx.lineTo(X(lastT), padT + ih); ctx.lineTo(X(points[0].t), padT + ih); ctx.closePath();
        ctx.fillStyle = 'rgba(99,102,241,0.15)';
        ctx.fill();

        // 折线
        ctx.beginPath();
        ctx.moveTo(X(points[0].t), Y(points[0].speed));
        for (let i = 1; i < points.length; i++) ctx.lineTo(X(points[i].t), Y(points[i].speed));
        ctx.strokeStyle = '#818cf8'; ctx.lineWidth = 2; ctx.lineJoin = 'round';
        ctx.stroke();

        // 最低点标记（红色）
        let minP = points[0];
        for (const p of points) if (p.speed < minP.speed) minP = p;
        ctx.beginPath(); ctx.arc(X(minP.t), Y(minP.speed), 4, 0, Math.PI * 2);
        ctx.fillStyle = '#f87171'; ctx.fill();
        // 最新点标记
        const lp = points[points.length - 1];
        ctx.beginPath(); ctx.arc(X(lp.t), Y(lp.speed), 4, 0, Math.PI * 2);
        ctx.fillStyle = '#34d399'; ctx.fill();
    }

    function scheduleDraw() {
        if (drawPending) return;
        drawPending = true;
        requestAnimationFrame(() => { drawPending = false; drawChart(); });
    }
    window.addEventListener('resize', scheduleDraw);

    // ---------- 运行控制 ----------
    function setRunning(b) {
        running = b;
        $('mStartBtn').disabled = b;
        $('mStopBtn').disabled = !b;
        $('mStatus').textContent = b ? '监测中…' : '已结束';
        $('mStatus').classList.toggle('live', b);
        if (b) {
            if (!progressTimer) progressTimer = setInterval(tickProgress, 1000);
        } else {
            clearInterval(progressTimer); progressTimer = null;
            tickProgress();
        }
    }

    function attach() {
        if (es) es.close();
        es = new EventSource('/monitor_stream');
        es.onmessage = (ev) => {
            let msg;
            try { msg = JSON.parse(ev.data); } catch (e) { return; }
            if (msg.type === 'meta') {
                meta = msg.meta;
                syncFromMeta();
                $('mChartUnit').textContent = '(' + unit() + ')';
            } else if (msg.type === 'points') {
                points = points.concat(msg.points);
                if (noDataTimer) { clearTimeout(noDataTimer); noDataTimer = null; }
                if ($('mEvents').textContent.indexOf('⚠️') === 0) {
                    $('mEventsCard').style.display = 'none';
                    $('mEvents').textContent = '';
                }
                updateStats();
                scheduleDraw();
                tickProgress();
            } else if (msg.type === 'done') {
                es.close(); es = null;
                if (noDataTimer) { clearTimeout(noDataTimer); noDataTimer = null; }
                finalStats = (msg.final && (msg.final.receiver || msg.final.sender)) || null;
                setRunning(false);
                updateStats();
                drawChart();
                if (msg.error) {
                    $('mEventsCard').style.display = '';
                    $('mEvents').textContent = msg.error;
                    $('mEventsCard').scrollIntoView({ behavior: 'smooth', block: 'center' });
                } else if (!points.length) {
                    $('mEventsCard').style.display = '';
                    $('mEvents').textContent = '没有采集到任何数据：目标可能没有运行 iperf3 -s，或防火墙拦截了端口。';
                }
                showVerdict();
            }
        };
        es.onerror = () => {
            // 连接断开：若任务仍在跑会自动重连（EventSource 默认行为）
        };
    }

    function showVerdict() {
        const s = updateStats();
        if (!s || s.n < 2) return;
        let variance = 0;
        for (const p of points) variance += Math.pow(p.speed - s.avg, 2);
        const std = Math.sqrt(variance / s.n);
        const cv = s.avg > 0 ? std / s.avg : 0;
        let grade, cls;
        if (cv <= 0.05) { grade = '非常稳定 ✅'; cls = 'good'; }
        else if (cv <= 0.15) { grade = '基本稳定 🙂'; cls = 'ok'; }
        else if (cv <= 0.30) { grade = '有明显波动 ⚠️'; cls = 'warn'; }
        else { grade = '不稳定 ❌'; cls = 'bad'; }
        let html = '<h2 class="monitor-title">稳定性评估</h2>';
        html += '<div class="verdict-grade ' + cls + '">' + grade + '</div>';
        html += '<p>波动系数 (CV)：<b>' + (cv * 100).toFixed(1) + '%</b>（越低越稳）</p>';
        html += '<p>平均 ' + fmt(s.avg) + ' · 最低 ' + fmt(s.min) + '（出现在 ' + fmtTime(s.minT) + '）· 最高 ' + fmt(s.max) + '</p>';
        if (finalStats && finalStats.total > 0) {
            html += '<p>UDP 丢包率：<b>' + finalStats.loss.toFixed(2) + '%</b>（' + finalStats.lost + '/' + finalStats.total + '）· 抖动 <b>' + finalStats.jitter.toFixed(3) + ' ms</b></p>';
        }
        if (s.retr > 0) html += '<p>TCP 累计重传：<b>' + s.retr + '</b> 次</p>';
        html += '<p class="hint">共 ' + s.n + ' 个采样点 · 时长 ' + fmtTime(meta ? meta.duration : 0) + '</p>';
        const v = $('mVerdict');
        v.innerHTML = html;
        v.style.display = '';
    }

    $('mStartBtn').addEventListener('click', async () => {
        if (running) return;
        const duration = $('mDuration').value === 'custom'
            ? parseInt($('mDurationCustom').value || '300', 10)
            : parseInt($('mDuration').value, 10);
        const body = {
            target: $('mTarget').value.trim(),
            port: $('mPort').value.trim() || '5201',
            protocol: proto,
            mode: dir,
            streams: proto === 'udp' ? 1 : parseInt($('mStreams').value || '1', 10),
            bandwidth: $('mBandwidth').value.trim() || '100M',
            duration: duration,
            interval: parseInt($('mInterval').value, 10),
            units: $('mUnits').value,
        };
        if (!body.target) { alert('请填写目标 IP'); return; }
        points = []; meta = null; finalStats = null;
        resetStats(); drawChart();
        $('mVerdict').style.display = 'none';
        $('mEventsCard').style.display = 'none';
        $('mEvents').textContent = '';
        try {
            const r = await fetch('/run_monitor', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            });
            const j = await r.json();
            if (!r.ok) { alert(j.error || '启动失败'); return; }
            meta = j.meta;
            setRunning(true);
            attach();
            applyMetricHint();
            startTs = Date.now();
            $('mProgressText').textContent = '正在连接目标，等待数据…';
            if (noDataTimer) clearTimeout(noDataTimer);
            noDataTimer = setTimeout(() => {
                if (running && points.length === 0) {
                    $('mEventsCard').style.display = '';
                    $('mEvents').textContent = '⚠️ 已超过 8 秒没有收到任何数据。\n请确认目标电脑（' + (meta ? meta.target : '') + '）上正在运行 iperf3 -s，且防火墙放行了 ' + (meta ? meta.port : '5201') + ' 端口。\nWindows 防火墙默认拦截入站连接：首次运行 iperf3 -s 弹出提示时务必点「允许访问」。';
                }
            }, 8000);
        } catch (e) {
            alert('请求失败: ' + e.message);
        }
    });

    $('mStopBtn').addEventListener('click', async () => {
        try { await fetch('/monitor_stop', { method: 'POST' }); } catch (e) { }
    });

    // ---------- 页面加载时恢复正在运行的监测 ----------
    fetch('/monitor_status').then((r) => r.json()).then((j) => {
        if (j.running) {
            meta = j.meta;
            syncFromMeta();
            showTab('monitor');
            setRunning(true);
            attach();
            startTs = Date.now();
        }
    }).catch(() => { });

    // ---------- 本机 IP 显示与一键填入 ----------
    fetch('/client_ip').then((r) => r.json()).then((j) => {
        const ip = j.ip || '';
        ['myIpQuick', 'myIpMonitor'].forEach((id) => {
            const el = $(id); if (el) el.textContent = ip || '未知';
        });
        const bind = (btnId, inputId) => {
            const b = $(btnId);
            if (b) b.addEventListener('click', () => {
                const t = $(inputId);
                if (t && ip) { t.value = ip; t.focus(); }
            });
        };
        bind('fillIpQuick', 'target');
        bind('fillIpMonitor', 'mTarget');
    }).catch(() => {
        ['myIpQuick', 'myIpMonitor'].forEach((id) => {
            const el = $(id); if (el) el.textContent = '检测失败';
        });
    });

    // ---------- 终端准备卡片 收起/展开 ----------
    const setupToggle = $('setupToggle');
    if (setupToggle) setupToggle.addEventListener('click', () => {
        const body = $('setupBody');
        const hidden = body.style.display === 'none';
        body.style.display = hidden ? '' : 'none';
        setupToggle.textContent = hidden ? '收起' : '展开';
    });

    $('mStreams').title = 'TCP 可 1-16 流；UDP 对 Windows 服务端仅支持单流（官方已知 bug），选 UDP 时自动锁定为 1。';
    ['mJitter', 'mLoss'].forEach((id) => {
        const el = $(id);
        if (el) el.title = '抖动与丢包率只在 UDP 模式下测量，且在测试结束时结算（iperf3 机制）。TCP 模式没有这两项指标。';
    });
    applyMetricHint();
    drawChart();
})();
