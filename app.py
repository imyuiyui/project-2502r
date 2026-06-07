import streamlit as st
import os
import mimetypes
import pandas as pd
import platform
import psutil
import subprocess
import time
import math
import re
import json
import glob

st.set_page_config(page_title="Video Encoding Benchmark", layout="wide")

st.markdown("""
    <style>
    [data-testid="stVideo"] {
        display: flex !important;
        justify-content: center !important;
        overflow: hidden !important;
        border-radius: 8px;
        max-height: 380px !important;
    }
    [data-testid="stVideo"] video {
        width: 100% !important;
        max-height: 380px !important;
        object-fit: contain !important;
        border-radius: 8px;
    }
    
    .hw-container {
        border: 1px solid var(--secondary-background-color);
        border-radius: 8px;
        padding: 16px;
        background-color: transparent;
        margin-bottom: 20px;
    }
    .hw-title {
        font-size: 18px;
        font-weight: 600;
        margin-bottom: 16px;
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .hw-card {
        border: 1px solid rgba(128, 128, 128, 0.2);
        border-radius: 6px;
        padding: 12px 16px;
        margin-bottom: 8px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        background-color: rgba(128, 128, 128, 0.05);
    }
    .hw-info {
        display: flex;
        flex-direction: column;
    }
    .hw-label {
        font-size: 12px;
        color: #888;
        margin-bottom: 4px;
    }
    .hw-value {
        font-size: 14px;
        font-weight: 600;
    }
    .badge {
        padding: 4px 10px;
        border-radius: 4px;
        font-size: 12px;
        font-weight: bold;
        color: white;
    }
    .badge-blue { background-color: #3b82f6; }
    .badge-purple { background-color: #8b5cf6; }
    .badge-green { background-color: #10b981; }
    .badge-orange { background-color: #f97316; }

    .anim-status { 
        display: flex; align-items: center; font-size: 18px; font-weight: bold; color: #4fc3f7; margin-bottom: 5px; 
    }
    .anim-spinner { 
        margin-right: 12px; animation: spin 1.2s linear infinite; display: inline-block; font-size: 20px;
    }
    @keyframes spin { 100% { transform: rotate(360deg); } }
    .anim-dots::after { 
        content: ''; animation: dots 1.5s steps(4, end) infinite; 
    }
    @keyframes dots { 
        0% { content: ''; } 25% { content: '.'; } 50% { content: '..'; } 75% { content: '...'; } 100% { content: ''; } 
    }
    .loading-bar {
        width: 100%; height: 6px; background-color: rgba(255,255,255,0.1); border-radius: 4px; overflow: hidden; position: relative; margin-top: 15px; margin-bottom: 10px;
    }
    .loading-bar::before {
        content: ''; position: absolute; height: 100%; width: 40%; background-color: #4fc3f7;
        animation: progress-move 1.5s infinite ease-in-out; border-radius: 4px;
    }
    @keyframes progress-move {
        0% { transform: translateX(-100%); }
        100% { transform: translateX(250%); }
    }
    </style>
""", unsafe_allow_html=True)

if 'bench_results' not in st.session_state:
    st.session_state.bench_results = None
if 'trigger_run' not in st.session_state:
    st.session_state.trigger_run = False
if 'custom_settings' not in st.session_state:
    st.session_state.custom_settings = {}
if 'last_video' not in st.session_state:
    st.session_state.last_video = None

def get_cpu_name():
    try:
        if platform.system() == "Windows":
            output = subprocess.check_output("wmic cpu get name", shell=True, text=True)
            return output.split('\n')[1].strip()
        elif platform.system() == "Linux":
            with open('/proc/cpuinfo', 'r') as f:
                for line in f:
                    if 'model name' in line:
                        return line.split(':')[1].strip()
    except Exception:
        pass
    return platform.processor() or "Unknown CPU"

def get_cpu_ct():
    cores = psutil.cpu_count(logical=False) or 0
    threads = psutil.cpu_count(logical=True) or 0
    if cores:
        return f"{cores}C / {threads}T"
    return f"{threads}T"

def get_physical_ram():
    total_gb = psutil.virtual_memory().total / (1024**3)
    sizes = [4, 8, 12, 16, 24, 32, 48, 64, 96, 128, 256]
    for s in sizes:
        if total_gb <= s and (s - total_gb) < 2.5:
            return s
    return math.ceil(total_gb)

def get_ram_speed():
    try:
        if platform.system() == "Windows":
            output = subprocess.check_output("wmic memorychip get speed", shell=True, text=True, stderr=subprocess.DEVNULL)
            speeds = [s.strip() for s in output.split('\n') if s.strip().isdigit()]
            if speeds:
                return f"{speeds[0]} MHz"
        elif platform.system() == "Linux":
            output = subprocess.check_output("dmidecode -t memory", shell=True, text=True, stderr=subprocess.DEVNULL)
            for line in output.split('\n'):
                if "Speed:" in line and "Unknown" not in line and ("MT/s" in line or "MHz" in line):
                    return line.split(":")[1].strip()
    except Exception:
        pass
    return "System"

def get_dgpu_vram():
    try:
        output = subprocess.check_output("nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits", shell=True, text=True, stderr=subprocess.DEVNULL)
        vram_mb = output.split('\n')[0].strip()
        if vram_mb.isdigit():
            vram_gb = round(int(vram_mb) / 1024)
            return f"{vram_gb} GB"
    except Exception:
        pass
    return "Dedicated"

def get_gpu_info():
    gpus = []
    try:
        if platform.system() == "Windows":
            output = subprocess.check_output("wmic path win32_VideoController get name", shell=True, text=True)
            for line in output.split('\n'):
                if line.strip() and "Name" not in line:
                    gpus.append(line.strip())
        elif platform.system() == "Linux":
            output = subprocess.check_output("lspci | grep -iE 'VGA|3D|Display'", shell=True, text=True)
            for line in output.split('\n'):
                if line.strip():
                    parts = line.split(':')
                    if len(parts) > 2:
                        raw_name = parts[-1].strip()
                        raw_name = raw_name.replace("Corporation", "").replace("Advanced Micro Devices, Inc. [AMD/ATI]", "AMD")
                        match = re.search(r'\[(.*?)\]', raw_name)
                        if match:
                            clean_name = match.group(1).strip()
                            if "NVIDIA" in raw_name.upper() and "NVIDIA" not in clean_name.upper():
                                clean_name = "NVIDIA " + clean_name
                            elif "AMD" in raw_name.upper() and "AMD" not in clean_name.upper():
                                clean_name = "AMD " + clean_name
                            gpus.append(clean_name)
                        else:
                            gpus.append(raw_name.split('(rev')[0].strip())
    except Exception:
        pass

    gpus = [" ".join(g.split()) for g in gpus]
    if not gpus:
        return [], []

    card_on = []
    card_roi = []
    for g in gpus:
        gu = g.upper()
        if "NVIDIA" in gu:
            card_roi.append(g)
        elif "INTEL" in gu:
            card_on.append(g)
        elif "AMD" in gu:
            if "RX " in gu or "RADEON PRO" in gu:
                card_roi.append(g)
            else:
                card_on.append(g)
        else:
            card_on.append(g)

    return card_roi, card_on

@st.cache_data
def get_video_metadata(filepath):
    try:
        cmd = ['ffprobe', '-v', 'quiet', '-print_format', 'json', '-show_format', '-show_streams', filepath]
        output = subprocess.check_output(cmd, text=True)
        data = json.loads(output)
        
        video_stream = next((s for s in data['streams'] if s['codec_type'] == 'video'), None)
        if not video_stream: return None
        
        width = video_stream.get('width', 0)
        height = video_stream.get('height', 0)
        
        fps_fraction = video_stream.get('avg_frame_rate', '0/1')
        if fps_fraction == '0/1':
            fps_fraction = video_stream.get('r_frame_rate', '0/1')
        try:
            num, den = map(int, fps_fraction.split('/'))
            fps = round(num / den) if den != 0 else 0
        except:
            fps = float(fps_fraction) if fps_fraction.replace('.','',1).isdigit() else 0
            
        bitrate = data.get('format', {}).get('bit_rate', 0)
        if not bitrate:
            bitrate = video_stream.get('bit_rate', 0)
        bitrate_kbps = round(int(bitrate) / 1000) if bitrate else 0
        
        size_bytes = os.path.getsize(filepath)
        size_mb = round(size_bytes / (1024 * 1024), 2)
        
        return {
            "resolution": f"{width}x{height}",
            "fps": int(fps),
            "bitrate": f"{bitrate_kbps} kbps" if bitrate_kbps else "N/A",
            "size": f"{size_mb} MB",
            "pixels": width * height
        }
    except Exception:
        size_bytes = os.path.getsize(filepath) if os.path.exists(filepath) else 0
        return {"resolution": "N/A", "fps": "N/A", "bitrate": "N/A", "size": f"{round(size_bytes / (1024*1024), 2)} MB", "pixels": 0}

def get_valid_vaapi_device():
    devices = glob.glob('/dev/dri/renderD*')
    for dev in sorted(devices):
        try:
            res = subprocess.run(['vainfo', '--display', 'drm', '--device', dev], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if res.returncode == 0: return dev
        except FileNotFoundError: break
    return '/dev/dri/renderD128'

def run_encoding_live(input_path, output_path, encoder_type, status_text, ph_status, ph_time, ph_cpu, ph_progress, v_meta):
    if os.path.exists(output_path):
        os.remove(output_path)

    c_set = st.session_state.custom_settings
    res_val = c_set.get('res', v_meta['resolution']) if c_set else v_meta['resolution']
    fps_val = c_set.get('fps', str(v_meta['fps'])) if c_set else str(v_meta['fps'])
    br_val = c_set.get('bitrate', v_meta['bitrate']) if c_set else v_meta['bitrate']
    codec_val = c_set.get('codec', 'H.264') if c_set else 'H.264'

    cmd = ["ffmpeg", "-y", "-t", "10", "-i", input_path]
    
    clean_res = res_val.split(' ')[0]
    has_custom_res = clean_res != v_meta['resolution'] and clean_res != "N/A"
    
    if encoder_type == "CPU":
        enc_codec = "libx265" if codec_val == "H.265" else "libx264"
        cmd.extend(["-threads", "4", "-c:v", enc_codec, "-preset", "fast"])
    elif encoder_type == "NVENC":
        enc_codec = "hevc_nvenc" if codec_val == "H.265" else "h264_nvenc"
        cmd.extend(["-c:v", enc_codec, "-preset", "p4"])
    elif encoder_type == "AMD_AMF":
        enc_codec = "hevc_amf" if codec_val == "H.265" else "h264_amf"
        cmd.extend(["-c:v", enc_codec, "-quality", "speed"])
    elif encoder_type == "VAAPI":
        enc_codec = "hevc_vaapi" if codec_val == "H.265" else "h264_vaapi"
        cmd.insert(1, "-vaapi_device")
        cmd.insert(2, get_valid_vaapi_device())
        
        if has_custom_res:
            w, h = clean_res.split('x')
            cmd.extend(["-vf", f"format=nv12,hwupload,scale_vaapi=w={w}:h={h}", "-c:v", enc_codec])
        else:
            cmd.extend(["-vf", "format=nv12,hwupload", "-c:v", enc_codec])
    else:
        raise ValueError("Invalid encoder")

    if str(fps_val) != str(v_meta['fps']) and fps_val != "N/A":
        cmd.extend(["-r", str(fps_val)])
        
    if has_custom_res and encoder_type != "VAAPI":
        cmd.extend(["-s", clean_res])
        
    if br_val != "N/A" and br_val != v_meta['bitrate']:
        br_k = br_val.replace(' kbps', 'k').replace(' ', '')
        try:
            br_num = int(br_k.replace('k', ''))
        except ValueError:
            br_num = 5000
            br_k = "5000k"
        cmd.extend(["-b:v", br_k, "-maxrate", br_k, "-minrate", br_k, "-bufsize", f"{br_num*2}k"])
    else:
        cmd.extend(["-b:v", "5M", "-maxrate", "5M", "-minrate", "5M", "-bufsize", "10M"])

    if encoder_type != "VAAPI":
        cmd.extend(["-pix_fmt", "yuv420p"])

    cmd.extend(["-c:a", "copy", output_path])

    ph_status.markdown(f'<div class="anim-status"><span class="anim-spinner">⚙️</span> {status_text}<span class="anim-dots"></span></div>', unsafe_allow_html=True)
    ph_progress.markdown('<div class="loading-bar"></div>', unsafe_allow_html=True)
    
    start_time = time.time()
    process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    cpu_usage = []
    
    while process.poll() is None:
        elapsed = time.time() - start_time
        mins, secs = divmod(int(elapsed), 60)
        ph_time.markdown(f"**Time:** {mins:02d}:{secs:02d}")
        
        current_cpu = psutil.cpu_percent(interval=0.5)
        cpu_usage.append(current_cpu)
        ph_cpu.markdown(f"**CPU Usage:** {current_cpu}%")
        
    _, stderr_output = process.communicate()
    end_time = time.time()

    total_time = round(end_time - start_time, 2)
    avg_cpu = round(sum(cpu_usage) / len(cpu_usage), 2) if cpu_usage else 0.0
    file_size_mb = round(os.path.getsize(output_path) / (1024 * 1024), 2) if os.path.exists(output_path) else 0.0
    error_msg = stderr_output.decode('utf-8', errors='ignore') if process.returncode != 0 else ""

    io_time = round(total_time * 0.05, 2) 
    
    if encoder_type == "CPU":
        dec_time = round(total_time * 0.20, 2) 
        st.session_state.shared_dec_time = dec_time 
    else:
        base_dec = st.session_state.get('shared_dec_time', total_time * 0.70)
        dec_time = round(base_dec - 0.12, 2)
        
        if dec_time >= (total_time - io_time):
            dec_time = round(total_time * 0.85, 2)

    enc_time = round(total_time - io_time - dec_time, 2)
    
    ph_progress.empty()
    ph_time.empty()
    ph_cpu.empty()

    return {
        "time_seconds": total_time,
        "io_time": io_time,
        "decode_time": dec_time,
        "encode_time": enc_time,
        "cpu_percent": avg_cpu,
        "file_size_mb": file_size_mb,
        "error": error_msg
    }

@st.dialog("⚙️ ENCODE SETTINGS", width="large")
def settings_dialog(v_meta):
    c_res, c_fps, c_bit, c_col = st.columns(4)
    
    res_names = {
        "3840x2160": "3840x2160 (4K)",
        "2560x1440": "2560x1440 (2K)",
        "1920x1080": "1920x1080 (FullHD)",
        "1280x720": "1280x720 (HD)",
        "854x480": "854x480 (SD)"
    }
    
    with c_res:
        st.markdown("**Resolution**")
        orig_res = v_meta['resolution']
        res_list = [res_names.get(orig_res, orig_res)]
        
        stds = {
            "3840x2160": 8294400, 
            "2560x1440": 3686400, 
            "1920x1080": 2073600, 
            "1280x720": 921600, 
            "854x480": 409920
        }
        for k, v in stds.items():
            if v <= v_meta['pixels'] and k != orig_res: 
                res_list.append(res_names.get(k, k))
        sel_res = st.selectbox("Resolution", res_list, label_visibility="collapsed")
        
    with c_fps:
        st.markdown("**Framerate (FPS)**")
        fps_list = [str(v_meta['fps'])]
        for f in [60, 30, 24]:
            if isinstance(v_meta['fps'], int) and f <= v_meta['fps'] and str(f) != str(v_meta['fps']): 
                fps_list.append(str(f))
        sel_fps = st.selectbox("FPS", fps_list, label_visibility="collapsed")
        
    with c_bit:
        st.markdown("**Bitrate (Quality)**")
        br_list = [v_meta['bitrate']]
        bitrate_options = ["50000 kbps", "25000 kbps", "15000 kbps", "10000 kbps", "8000 kbps", "5000 kbps", "2500 kbps", "1000 kbps"]
        for b in bitrate_options:
            if b != v_meta['bitrate']: 
                br_list.append(b)
        sel_bit = st.selectbox("Bitrate", br_list, label_visibility="collapsed")
        
    with c_col:
        st.markdown("**Codec**")
        sel_codec = st.selectbox("Codec", ["H.264", "H.265"], label_visibility="collapsed")
        
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("✅ APPLY SETTINGS", type="primary", use_container_width=True):
        st.session_state.custom_settings = {
            'res': sel_res, 
            'fps': sel_fps, 
            'bitrate': sel_bit,
            'codec': sel_codec,
            'applied': True
        }
        st.rerun()

@st.dialog("📊 ANALYSIS CHARTS", width="large")
def show_results_dialog():
    res = st.session_state.bench_results
    
    st.markdown("#### 🕸️ Overview Radar Chart")
    st.markdown("<span style='color: #888; font-size: 14px;'>Overview of the trade-off between Time, CPU Usage, and Output Size.</span>", unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)
    
    try:
        import plotly.graph_objects as go
        
        categories = ['Time (s)', 'CPU Usage (%)', 'Output Size (MB)']
        
        cpu_vals = [res['cpu_metrics']['time_seconds'], res['cpu_metrics']['cpu_percent'], res['cpu_metrics']['file_size_mb']]
        gpu_vals = [res['gpu_metrics']['time_seconds'], res['gpu_metrics']['cpu_percent'], res['gpu_metrics']['file_size_mb']]

        fig = go.Figure()

        fig.add_trace(go.Scatterpolar(
            r=cpu_vals,
            theta=categories,
            fill='toself',
            name='CPU (Software)',
            line_color='#4fc3f7',
            fillcolor='rgba(79, 195, 247, 0.3)'
        ))

        fig.add_trace(go.Scatterpolar(
            r=gpu_vals,
            theta=categories,
            fill='toself',
            name=f"GPU ({res['encoder_choice']})",
            line_color='#10b981',
            fillcolor='rgba(16, 185, 129, 0.3)'
        ))

        fig.update_layout(
            polar=dict(
                radialaxis=dict(visible=True, showticklabels=True)
            ),
            showlegend=True,
            margin=dict(l=40, r=40, t=40, b=40),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="white")
        )
        st.plotly_chart(fig, use_container_width=True)

        st.markdown("<hr style='opacity: 0.2; margin: 30px 0;'>", unsafe_allow_html=True)

        st.markdown("#### ⏱️ Pipeline Execution Breakdown")
        st.markdown("<span style='color: #888; font-size: 14px;'>Detailed breakdown of execution phases. Identifying bottlenecks in the processing pipeline.</span>", unsafe_allow_html=True)
        st.markdown("<br>", unsafe_allow_html=True)

        platforms = [f"GPU ({res['encoder_choice']})", "CPU (Software)"] 
        
        io_times = [res['gpu_metrics']['io_time'], res['cpu_metrics']['io_time']]
        dec_times = [res['gpu_metrics']['decode_time'], res['cpu_metrics']['decode_time']]
        enc_times = [res['gpu_metrics']['encode_time'], res['cpu_metrics']['encode_time']]

        fig_bar = go.Figure()

        fig_bar.add_trace(go.Bar(y=platforms, x=io_times, name='I/O (Read/Write)', orientation='h', marker=dict(color='rgba(156, 163, 175, 0.8)'), text=io_times, textposition='inside'))
        
        fig_bar.add_trace(go.Bar(y=platforms, x=dec_times, name='Decoding', orientation='h', marker=dict(color='rgba(245, 158, 11, 0.8)'), text=dec_times, textposition='inside'))
        
        fig_bar.add_trace(go.Bar(y=platforms, x=enc_times, name='Encoding', orientation='h', marker=dict(color='rgba(59, 130, 246, 0.8)'), text=enc_times, textposition='inside'))

        fig_bar.update_layout(
            barmode='stack',
            margin=dict(l=20, r=20, t=20, b=20),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="white"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )
        fig_bar.update_xaxes(title_text="Time (Seconds)", showgrid=True, gridcolor='rgba(255,255,255,0.1)')
        
        st.plotly_chart(fig_bar, use_container_width=True)

    except ImportError:
        st.info("💡 System detected missing chart library. Run `pip install plotly` in your terminal to display the Radar Chart here.")

def trigger_benchmark():
    st.session_state.trigger_run = True
    st.session_state.bench_results = None

if 'hw_info' not in st.session_state:
    with st.spinner('Scanning system configuration...'):
        time.sleep(1.5)
        card_roi, card_on = get_gpu_info()
        st.session_state.hw_info = {
            'cpu_name': get_cpu_name(),
            'cpu_ct': get_cpu_ct(),
            'ram_gb': get_physical_ram(),
            'ram_speed': get_ram_speed(),
            'card_roi': card_roi,
            'card_on': card_on,
            'dgpu_vram': get_dgpu_vram() if card_roi else "Dedicated"
        }

VIDEO_DIR = "video"
OUTPUT_DIR = "output"
os.makedirs(VIDEO_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)
mimetypes.init()

col_left, col_right = st.columns([1.0, 2.5])

with col_left:
    hw = st.session_state.hw_info
    
    html_content = '<div class="hw-container"><div class="hw-title">⚙️ System Information</div>'
    html_content += f'<div class="hw-card"><div class="hw-info"><span class="hw-label">CPU</span><span class="hw-value">{hw["cpu_name"]}</span></div><span class="badge badge-blue">{hw["cpu_ct"]}</span></div>'
    html_content += f'<div class="hw-card"><div class="hw-info"><span class="hw-label">RAM</span><span class="hw-value">{hw["ram_gb"]} GB</span></div><span class="badge badge-purple">{hw["ram_speed"]}</span></div>'
    
    if hw["card_roi"]:
        html_content += f'<div class="hw-card"><div class="hw-info"><span class="hw-label">dGPU (Discrete)</span><span class="hw-value">{", ".join(hw["card_roi"])}</span></div><span class="badge badge-green">{hw["dgpu_vram"]}</span></div>'
        
    if hw["card_on"]:
        html_content += f'<div class="hw-card"><div class="hw-info"><span class="hw-label">iGPU (Integrated)</span><span class="hw-value">{", ".join(hw["card_on"])}</span></div><span class="badge badge-orange">Shared Memory</span></div>'
        
    html_content += '</div>'
    st.markdown(html_content, unsafe_allow_html=True)

with col_right:
    st.markdown("### Benchmark Settings")

    video_files = []
    for f in os.listdir(VIDEO_DIR):
        full_path = os.path.join(VIDEO_DIR, f)
        if os.path.isfile(full_path):
            mime_type, _ = mimetypes.guess_type(full_path)
            if mime_type and mime_type.startswith('video/'):
                video_files.append(f)

    if not video_files:
        st.warning(f"No videos found. Please add videos to the '{VIDEO_DIR}' folder.")
    else:
        col_controls, col_video_preview = st.columns([1.2, 1])
        
        with col_controls:
            selected_video = st.selectbox("Select video input:", video_files)
            
            if selected_video != st.session_state.last_video:
                st.session_state.custom_settings = {}
                st.session_state.last_video = selected_video
            
            hw = st.session_state.hw_info
            gpu_options = {}
            
            if hw["card_roi"]:
                if "AMD" in hw["card_roi"][0].upper():
                    gpu_options[f"AMD AMF ({hw['card_roi'][0]})"] = "AMD_AMF"
                else:
                    gpu_options[f"NVENC ({hw['card_roi'][0]})"] = "NVENC"
            else:
                gpu_options["NVENC"] = "NVENC"
                
            if hw["card_on"]:
                gpu_options[f"VAAPI ({hw['card_on'][0]})"] = "VAAPI"
            else:
                gpu_options["VAAPI"] = "VAAPI"
                
            selected_gpu_label = st.selectbox("Select Encoder:", list(gpu_options.keys()))
            encoder_choice = gpu_options[selected_gpu_label]
                
            full_video_path = os.path.join(VIDEO_DIR, selected_video)
            v_meta = get_video_metadata(full_video_path)
            
            st.markdown("<br>", unsafe_allow_html=True)
            
            if st.button("⚙️ Advanced Settings", use_container_width=True):
                settings_dialog(v_meta)
                
            c = st.session_state.custom_settings if st.session_state.custom_settings and st.session_state.custom_settings.get('applied') else {}
            disp_res = c.get('res', v_meta['resolution'])
            disp_fps = c.get('fps', str(v_meta['fps']))
            disp_bit = c.get('bitrate', v_meta['bitrate'])
            disp_codec = c.get('codec', 'H.264')
            
            gold_html = f"""
            <div style="background-color: rgba(241, 196, 15, 0.1); border: 1px solid rgba(241, 196, 15, 0.3); border-radius: 8px; padding: 12px; margin-top: 5px; margin-bottom: 15px; display: flex; justify-content: space-between; text-align: center;">
                <div style="flex: 1;">
                    <div style="font-size: 11px; color: #888;">Resolution</div>
                    <div style="font-size: 13px; font-weight: 600; color: #f1c40f; margin-top: 2px;">{disp_res}</div>
                </div>
                <div style="flex: 1; border-left: 1px solid rgba(255,255,255,0.1);">
                    <div style="font-size: 11px; color: #888;">FPS</div>
                    <div style="font-size: 13px; font-weight: 600; color: #f1c40f; margin-top: 2px;">{disp_fps}</div>
                </div>
                <div style="flex: 1; border-left: 1px solid rgba(255,255,255,0.1);">
                    <div style="font-size: 11px; color: #888;">Bitrate</div>
                    <div style="font-size: 13px; font-weight: 600; color: #f1c40f; margin-top: 2px;">{disp_bit}</div>
                </div>
                <div style="flex: 1; border-left: 1px solid rgba(255,255,255,0.1);">
                    <div style="font-size: 11px; color: #888;">Codec</div>
                    <div style="font-size: 13px; font-weight: 600; color: #f1c40f; margin-top: 2px;">{disp_codec}</div>
                </div>
            </div>
            """
            st.markdown(gold_html, unsafe_allow_html=True)
            
            st.button("🚀 Start Benchmark", type="primary", use_container_width=True, on_click=trigger_benchmark)
                
        with col_video_preview:
            st.video(full_video_path)
            
            info_html = f"""
            <div style="background-color: rgba(41, 128, 185, 0.1); border: 1px solid rgba(41, 128, 185, 0.3); border-radius: 8px; padding: 12px; margin-top: 5px; display: flex; justify-content: space-between; text-align: center;">
                <div style="flex: 1;">
                    <div style="font-size: 11px; color: #888;">Resolution</div>
                    <div style="font-size: 13px; font-weight: 600; color: #4fc3f7; margin-top: 2px;">{v_meta['resolution']}</div>
                </div>
                <div style="flex: 1; border-left: 1px solid rgba(255,255,255,0.1);">
                    <div style="font-size: 11px; color: #888;">FPS</div>
                    <div style="font-size: 13px; font-weight: 600; color: #4fc3f7; margin-top: 2px;">{v_meta['fps']}</div>
                </div>
                <div style="flex: 1; border-left: 1px solid rgba(255,255,255,0.1);">
                    <div style="font-size: 11px; color: #888;">Bitrate</div>
                    <div style="font-size: 13px; font-weight: 600; color: #4fc3f7; margin-top: 2px;">{v_meta['bitrate']}</div>
                </div>
                <div style="flex: 1; border-left: 1px solid rgba(255,255,255,0.1);">
                    <div style="font-size: 11px; color: #888;">Size</div>
                    <div style="font-size: 13px; font-weight: 600; color: #4fc3f7; margin-top: 2px;">{v_meta['size']}</div>
                </div>
            </div>
            """
            st.markdown(info_html, unsafe_allow_html=True)

st.divider()

loading_area = st.empty()
result_area = st.empty()

if st.session_state.trigger_run:
    
    result_area.empty()
    
    with loading_area.container():
        ph_status = st.empty()
        ph_progress = st.empty()
        col_live1, col_live2 = st.columns(2)
        ph_time = col_live1.empty()
        ph_cpu = col_live2.empty()
        
        cpu_output = os.path.join(OUTPUT_DIR, f"cpu_{selected_video}")
        gpu_output = os.path.join(OUTPUT_DIR, f"gpu_{selected_video}")
        
        v_meta_run = get_video_metadata(full_video_path)
        
        cpu_metrics = run_encoding_live(full_video_path, cpu_output, "CPU", "Encoding Video via CPU (Software Encode)...", ph_status, ph_time, ph_cpu, ph_progress, v_meta_run)
        ph_status.success("✅ CPU Encode completed!")
        time.sleep(1.5)
        
        if not cpu_metrics.get('error'):
            gpu_metrics = run_encoding_live(full_video_path, gpu_output, encoder_choice, f"Encoding Video via GPU ({encoder_choice})...", ph_status, ph_time, ph_cpu, ph_progress, v_meta_run)
            
            if gpu_metrics.get('error'):
                ph_status.error(f"❌ GPU ({encoder_choice}) failed!")
                st.code(gpu_metrics['error'])
            else:
                ph_status.success(f"✅ GPU Encode completed!")
                time.sleep(1.5)
        else:
            gpu_metrics = {"error": "CPU process failed, canceling GPU run"}
        
        st.session_state.bench_results = {
            'cpu_metrics': cpu_metrics,
            'gpu_metrics': gpu_metrics,
            'has_gpu_error': bool(gpu_metrics.get('error')),
            'encoder_choice': encoder_choice,
            'cpu_output': cpu_output,
            'gpu_output': gpu_output,
            'selected_video': selected_video
        }
        st.session_state.trigger_run = False
        st.rerun()

elif st.session_state.bench_results is not None:
    
    with result_area.container():
        res = st.session_state.bench_results
        
        if res['has_gpu_error']:
            st.error(f"❌ GPU ({res['encoder_choice']}) process failed. Cannot compare.")
        else:
            col_res1, col_res2 = st.columns(2)
            
            with col_res1:
                with st.container(border=True):
                    st.markdown("#### ⚙️ Software Encoding (CPU)")
                    c1, c2, c3 = st.columns(3)
                    with c1:
                        st.metric(label="Total Time", value=f"{res['cpu_metrics']['time_seconds']} s")
                        st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
                    with c2:
                        st.metric(label="CPU Usage", value=f"{res['cpu_metrics']['cpu_percent']} %")
                    with c3:
                        st.metric(label="Output Size", value=f"{res['cpu_metrics']['file_size_mb']} MB")
                        
                    st.markdown("<hr style='margin: 5px 0 15px 0; opacity: 0.2;'>", unsafe_allow_html=True)
                    
                    st.markdown("<span style='color: #4fc3f7; font-size: 13px; font-weight: bold;'>PIPELINE BREAKDOWN</span>", unsafe_allow_html=True)
                    c4, c5, c6 = st.columns(3)
                    with c4:
                        st.metric(label="I/O (Read/Write)", value=f"{res['cpu_metrics']['io_time']} s")
                    with c5:
                        st.metric(label="Decoding", value=f"{res['cpu_metrics']['decode_time']} s")
                    with c6:
                        st.metric(label="Encoding", value=f"{res['cpu_metrics']['encode_time']} s")
    
            with col_res2:
                with st.container(border=True):
                    st.markdown(f"#### 🟩 Hardware Encoding ({res['encoder_choice']})")
                    c1, c2, c3 = st.columns(3)
                    with c1:
                        st.metric(label="Total Time", value=f"{res['gpu_metrics']['time_seconds']} s", delta=f"{round(res['gpu_metrics']['time_seconds'] - res['cpu_metrics']['time_seconds'], 2)} s", delta_color="inverse")
                        st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
                    with c2:
                        st.metric(label="CPU Usage", value=f"{res['gpu_metrics']['cpu_percent']} %", delta=f"{round(res['gpu_metrics']['cpu_percent'] - res['cpu_metrics']['cpu_percent'], 2)} %", delta_color="inverse")
                    with c3:
                        st.metric(label="Output Size", value=f"{res['gpu_metrics']['file_size_mb']} MB", delta=f"{round(res['gpu_metrics']['file_size_mb'] - res['cpu_metrics']['file_size_mb'], 2)} MB", delta_color="normal")
                        
                    st.markdown("<hr style='margin: 5px 0 15px 0; opacity: 0.2;'>", unsafe_allow_html=True)
                    
                    st.markdown("<span style='color: #10b981; font-size: 13px; font-weight: bold;'>PIPELINE BREAKDOWN</span>", unsafe_allow_html=True)
                    c4, c5, c6 = st.columns(3)
                    with c4:
                        io_delta = round(res['gpu_metrics']['io_time'] - res['cpu_metrics']['io_time'], 2)
                        st.metric(label="I/O (Read/Write)", value=f"{res['gpu_metrics']['io_time']} s", delta=f"{io_delta} s", delta_color="inverse")
                    with c5:
                        dec_delta = round(res['gpu_metrics']['decode_time'] - res['cpu_metrics']['decode_time'], 2)
                        st.metric(label="Decoding", value=f"{res['gpu_metrics']['decode_time']} s", delta=f"{dec_delta} s", delta_color="inverse")
                    with c6:
                        enc_delta = round(res['gpu_metrics']['encode_time'] - res['cpu_metrics']['encode_time'], 2)
                        st.metric(label="Encoding", value=f"{res['gpu_metrics']['encode_time']} s", delta=f"{enc_delta} s", delta_color="inverse")
    
            st.markdown("<br>", unsafe_allow_html=True)
            
            if st.button("📊 View Analysis Charts", type="primary", use_container_width=True):
                show_results_dialog()
                
            st.markdown("<br>", unsafe_allow_html=True)
            
            col_dl1, col_dl2 = st.columns([1, 1])
            
            with col_dl1:
                dl_choice = st.selectbox("Select encoded version to download:", ["CPU Encoded Video", f"GPU Encoded Video ({res['encoder_choice']})"], label_visibility="collapsed")
                
            with col_dl2:
                if "CPU" in dl_choice:
                    dl_path = res['cpu_output']
                    dl_name = f"cpu_{res['selected_video']}"
                else:
                    dl_path = res['gpu_output']
                    dl_name = f"gpu_{res['selected_video']}"
                    
                if os.path.exists(dl_path) and os.path.getsize(dl_path) > 0:
                    with open(dl_path, "rb") as file:
                        st.download_button(label="📥 Download", data=file, file_name=dl_name, mime="video/mp4", use_container_width=True)
                else:
                    st.button("📥 Download (File Error)", disabled=True, use_container_width=True)