# YTDownload — YouTube ভিডিও ও অডিও ডাউনলোড ওয়েবসাইট

Search করে, লিংক বসিয়ে, অথবা YouTube app থেকে Share করে — MP4 (144p–4K, সাউন্ডসহ) ও MP3/M4A ডাউনলোড।

## কেন দুই অংশ?
শুধু static website দিয়ে YouTube থেকে ডাউনলোড হয় না (browser-এর CORS বাধা)। তাই:
- **Frontend** (Netlify) — সুন্দর website, search/share/link UI
- **Backend** (Render/Railway) — yt-dlp + ffmpeg দিয়ে আসল ডাউনলোড তৈরি করে

## Live করার ধাপ
### ১) Backend (আগে এটা)
1. https://render.com -এ free account খুলুন (GitHub/Google দিয়ে)
2. New → Web Service → এই backend folder-এর ZIP GitHub repo-তে তুলে connect করুন, অথবা Docker deploy বেছে নিন (`Dockerfile` + `render.yaml` তৈরি আছে)
3. Deploy শেষে URL পাবেন, যেমন `https://ytdownload-api.onrender.com`
   - বিকল্প: Railway (railway.app) বা Hugging Face Spaces (Docker)
### ২) Frontend
1. Netlify-তে `YTDownload-web-netlify-v1.zip` manual deploy করুন
2. Site খুলে ⚙ Settings-এ backend URL বসিয়ে Save করুন (একবারই, browser-এ save থাকে)
   - অথবা deploy-এর আগে `config.js`-এ `window.YTDL_API_BASE="https://..."` বসিয়ে দিন
### ৩) Share করে ডাউনলোড (Android)
Site-টি Chrome-এ খুলে ⋮ → "Add to Home screen / Install app" করুন। এরপর YouTube app-এ Share চাপলে তালিকায় YTDownload আসবে।

## সৎ সীমা
- Render free backend ঘুমিয়ে থাকে — প্রথম অনুরোধে ৩০–৬০ সেকেন্ড লাগতে পারে, বড় ভিডিও ধীর হবে
- YouTube মাঝে মাঝে datacenter IP block করে ("bot" error) — কিছুক্ষণ পরে আবার চেষ্টা করুন
- Private / members-only / age-restricted / চলমান live ডাউনলোড হয় না (পরিষ্কার Bangla error দেখাবে)
- শুধু নিজের বা অনুমতি আছে এমন ভিডিও ডাউনলোড করুন; copyright আইন মেনে চলুন

## API
- `GET /api/search?q=` · `GET /api/info?url=` · `POST /api/download` · `GET /api/job/{id}` · `GET /api/file/{id}` · `GET /api/health`


## v1.1 (2026-12-22)
- Dockerfile-এ Deno যোগ করা হয়েছে এবং `yt-dlp[default]` (EJS solver scripts) ব্যবহার করা হয়েছে। এগুলো ছাড়া Render-এর container-এ YouTube-এর উচ্চ quality-র (720p/1080p/4K) format হারিয়ে যেতে পারত।
- `/api/health` এখন ffmpeg, deno ও yt-dlp version জানায় — deploy-এর পর তিনটাই যাচাই করা যাবে।
