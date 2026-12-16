// Cloudflare Worker entry for the static OMEGA build.
// All requests are served from the built assets (dist/).
export default {
  async fetch(request, env) {
    return env.ASSETS.fetch(request);
  },
};
