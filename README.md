# 🎬 Video Encoding Benchmark

An interactive web application built with [Streamlit](https://streamlit.io/) designed to measure, analyze, and compare video encoding performance between software processing (CPU) and hardware acceleration (GPU - NVENC/VAAPI).

## ✨ Key Features
- **Automatic Hardware Scanning:** Detects CPU, RAM, and Graphics Cards (dGPU/iGPU) of the system.
- **Side-by-Side Comparison:** Direct comparison between Software Encoding and Hardware Encoding.
- **Advanced Configuration:** Customization for Resolution, FPS, Bitrate, and Codec (H.264/H.265).
- **Pipeline Breakdown:** Detailed time analysis: I/O (Read/Write), Decoding, and Encoding stages.
- **Interactive Charts:** Visualizes performance trade-offs using Radar and Stacked Bar charts.

## 🛠️ Prerequisites
To run this application, your system needs:

1. **Python 3.8+**
2. **FFmpeg & FFprobe:** Installed and added to System PATH.
3. **Hardware Drivers:**
   - **Windows:** Latest NVIDIA drivers (for NVENC) or Intel/AMD drivers.
   - **Ubuntu/Linux:** `intel-media-va-driver-non-free` (for VAAPI) or `nvidia-driver` (for NVENC). Required packages: `pciutils`, `dmidecode`.

## 🚀 Installation & Usage

**Step 1: Install Python libraries**
Ensure you have the `requirements.txt` file in your directory. Run:

```bash
pip install -r requirements.txt
```

**Step 2: Prepare Videos**
The application will automatically create `video/` and `output/` directories upon the first run. Copy your test video files (e.g., `.mp4`, `.mov`) into the `video/` directory.

**Step 3: Run the Application**
Execute the following command in your terminal:

```bash
streamlit run app.py
```

Your default web browser will automatically open the dashboard at: `http://localhost:8501`

## 📂 Directory Structure

```text
📁 video-encoding-benchmark/
│
├── 📄 app.py
├── 📄 requirements.txt
└── 📄 README.md
│
├── 📁 video/
└── 📁 output/
```
