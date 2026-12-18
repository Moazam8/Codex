# Local video studio

An independent recreation of the [OpusClip landing page](https://www.opus.pro/new?_stsgnoredir=1) with a working single-user video editor. The interface includes both observed desktop layouts, mobile navigation, a chapter-controlled demo, interactive examples and FAQs.

## Windows 10 and 11 (x64)

1. Extract the complete ZIP to a permanent folder with a short path, such as `C:\VideoStudio`. If you cloned this repository, use the existing checkout.
2. Double-click **Start Video Studio.cmd**. The portable edition includes the runtime and English caption model. The smaller source download uses PowerShell on first launch to fetch Python, then downloads the rest of the tools into the app folder. Keep the window open until setup finishes.
3. The launcher creates **Local Video Studio** on your desktop and opens the editor in your default browser. Keep the console open while editing. Use Ctrl+C to stop it after saving your exports.

The launcher looks for a free local port starting at 3000 and prints the address. If Windows prevents shortcut creation, use the same command file to reopen the app. Keep the folder in place so the shortcut works. The preview videos and link imports need internet access. Local uploads, clipping, captions and exports work offline once the runtime is installed.

## Run with your existing Python and FFmpeg

Use Python 3.12 and an [FFmpeg](https://ffmpeg.org/download.html) installation with `ffprobe`, `libx264`, AAC and the `subtitles` filter on your PATH. For YouTube imports, install a current Node.js LTS runtime too.

From the repository folder, run the following command.

```sh
python start.py
```

Use `python3` if that is the Python command on your machine. The launcher creates a local virtual environment, installs dependencies and downloads the English Whisper Tiny model (113 MiB) from the sherpa-onnx release. It checks the archive's SHA-256 before installation. Pass `--no-model` to skip the download. The editor also works with captions off.

Open `http://127.0.0.1:3000/new?_stsgnoredir=1` on the machine running the app. For the centered desktop layout, use `/new?layout=center`. Stop the server with Ctrl+C. Keep it bound to the local machine. There is no user authentication or tenant isolation.

## Try an export

1. Use the plus button to choose a video, drag one onto the page, or paste a video link. Only process footage you have permission to use.
2. Select **Get free clips** for highlights or **Auto-edit** to reframe and caption the full video. Choose a ratio and caption style, then generate.
3. Preview the results and download the MP4 files and available SRT captions. **My clips** reopens the latest project in this tab. Download files before replacing a project or stopping the server.

For a quick test, paste the [MDN sample video](https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4) into the link field. Use a video with clear English speech to test captions.

## What runs locally

- FFmpeg processes uploads up to 1 GiB and one hour, up to 4K. Auto-edit accepts up to ten minutes. The source is removed after processing. Temporary exports can be deleted from the results panel. They are also cleared on normal server shutdown or on new submissions after an hour.
- Highlight selection ranks motion and audio energy and favors quieter cut points. It selects up to ten non-overlapping 15, 30 or 60 second clips. A shorter input yields a single short export.
- Crops are centered. Whisper generates English captions with estimated phrase timings. Review speech recognition and timing before sharing.
- Direct HTTPS MP4, M4V, MOV, MKV and WebM links require the host to permit cross-origin downloads. YouTube and Vimeo links use yt-dlp for public single videos. Providers can restrict access. Upload a local file if an import fails.

## Scope and credits

This is a local review project, unaffiliated with OpusClip. The promotional copy and FAQ describe OpusClip's commercial service. The editor here uses independent processing code. It does not implement OpusClip's private models, accounts, plan management, social scheduling or publishing. Sign-in, pricing and resource links lead to official external sites. This app has no credential form or analytics.

The reference page's wordmark, copy, demo media and creator imagery belong to their respective owners. Public demo assets load from the original CDNs, and the editor demonstration uses the Rive web runtime. These sections require network access and can change if the source assets change. Use your own branding and licensed assets before public distribution. Geist is included under the [SIL Open Font License](static/assets/GEIST-LICENSE.txt).

## Development

With the virtual environment active, install the test dependencies and run the tests.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The tests generate a video with FFmpeg, render multiple highlights, probe the downloaded streams and check byte ranges, deletion and input validation. No external media or model is required for the tests.
