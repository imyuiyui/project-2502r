import subprocess
import time
import psutil
import os
import glob

def get_valid_vaapi_device():
    devices = glob.glob('/dev/dri/renderD*')
    for dev in sorted(devices):
        try:
            res = subprocess.run(['vainfo', '--display', 'drm', '--device', dev], 
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if res.returncode == 0:
                return dev 
        except FileNotFoundError:
            break 
    return '/dev/dri/renderD128' 

def run_encoding(input_path, output_path, encoder_type):
    if os.path.exists(output_path):
        os.remove(output_path)

    if encoder_type == "CPU":
        cmd = ["ffmpeg", "-y", "-t", "10", "-i", input_path, "-threads", "4", "-c:v", "libx264", "-preset", "fast", "-b:v", "5M", "-maxrate", "5M", "-bufsize", "10M", "-pix_fmt", "yuv420p", "-c:a", "copy", output_path]
    elif encoder_type == "NVENC":
        cmd = ["ffmpeg", "-hwaccel", "cuda", "-y", "-t", "10", "-i", input_path, "-c:v", "h264_nvenc", "-preset", "p4", "-b:v", "5M", "-maxrate", "5M", "-bufsize", "10M", "-pix_fmt", "yuv420p", "-c:a", "copy", output_path]
    elif encoder_type == "VAAPI":
        best_device = get_valid_vaapi_device()
        cmd = ["ffmpeg", "-hwaccel", "vaapi", "-hwaccel_device", best_device, "-y", "-t", "10", "-i", input_path, "-vf", "format=nv12,hwupload", "-c:v", "h264_vaapi", "-b:v", "5M", "-maxrate", "5M", "-bufsize", "10M", "-c:a", "copy", output_path]
    else:
        raise ValueError("Invalid encoder")

    start_time = time.time()
    
    process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    cpu_usage = []
    
    while process.poll() is None:
        cpu_usage.append(psutil.cpu_percent(interval=0.5))
        
    _, stderr_output = process.communicate()
    
    end_time = time.time()

    total_time = round(end_time - start_time, 2)
    avg_cpu = round(sum(cpu_usage) / len(cpu_usage), 2) if cpu_usage else 0.0
    file_size_mb = round(os.path.getsize(output_path) / (1024 * 1024), 2) if os.path.exists(output_path) else 0.0

    error_msg = ""
    if process.returncode != 0:
        error_msg = stderr_output.decode('utf-8', errors='ignore')

    return {
        "time_seconds": total_time,
        "cpu_percent": avg_cpu,
        "file_size_mb": file_size_mb,
        "error": error_msg
    }