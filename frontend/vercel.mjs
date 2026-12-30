// Vercel runs this file at build time.
//
// The browser only ever talks to the frontend's own address. Vercel passes /api on to the
// Django project, so the session and CSRF cookies stay first-party and no CORS access is
// needed. Two *.vercel.app addresses cannot share cookies, so calling Django directly from
// the browser would break sign-in.
const backend = (process.env.BACKEND_URL || "").trim().replace(/\/+$/, "");

if (!/^https:\/\/[^/\s]+$/.test(backend)) {
  throw new Error(
    "Set BACKEND_URL in the Vercel frontend project to the backend's address, such as https://my-backend.vercel.app",
  );
}

export const config = {
  framework: "vite",
  rewrites: [
    { source: "/api/(.*)", destination: `${backend}/api/$1` },
    // Links from emails, such as /verify-email, open the single-page app. Missing assets stay 404.
    { source: "/((?!assets/).*)", destination: "/index.html" },
  ],
  headers: [
    {
      source: "/(.*)",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "same-origin" },
      ],
    },
  ],
};
