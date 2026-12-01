# GIF Studio

Turn any **JPG**, **JPEG**, or **PNG** image into a smooth, seamlessly looping animated GIF in one click.

## Features

- Upload `.jpg`, `.jpeg`, or `.png` images (including transparent PNGs & EXIF-rotated phone photos)
- Click anywhere on your image to choose the focal point
- 6 animation presets: **Cinematic**, **Ken Burns**, **Zoom Out**, **Breathe**, **Float**, **Sway**
- Customize aspect ratio (`Original`, `1:1`, `16:9`, `9:16`, `4:5`), intensity, FPS, smoothness, size, and PNG background color
- One-click GIF preview and download

## Run Locally

```bash
cd gif-studio
pip install -r requirements.txt
uvicorn app:app --reload
```

Then open `http://127.0.0.1:8000` in your browser.

## Deploy on Render

1. Push the `gif-studio/` folder as its own GitHub repository:
   ```bash
   cd gif-studio
   git init
   git add .
   git commit -m "Initial GIF Studio web app"
   git branch -M main
   git remote add origin https://github.com/<your-username>/<your-repo>.git
   git push -u origin main
   ```
2. On [Render](https://render.com):
   - **Option A (Blueprint):** Click **New +** -> **Blueprint**, connect your repo, and Render reads `render.yaml` automatically.
   - **Option B (Manual Web Service):** Click **New +** -> **Web Service**, connect your repo, and set:
     - **Runtime:** `Python 3`
     - **Build Command:** `pip install -r requirements.txt`
     - **Start Command:** `uvicorn app:app --host 0.0.0.0 --port $PORT`
     - **Health Check Path:** `/health`
