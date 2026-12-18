/** @type {import('next').NextConfig} */
// NEXT_DIST_DIR lets a production build run without touching a running dev server's .next folder.
export default { reactStrictMode: true, distDir: process.env.NEXT_DIST_DIR || ".next" };
