import { readFileSync } from 'node:fs'
import { resolver } from './qa-redirect.mjs'
export function imagePreview(path) {
  function setup(server) {
    const redirect = resolver(JSON.parse(readFileSync(path, 'utf8')).diagrams)
    server.middlewares.use(async (req, res, next) => {
      if (!req.url?.startsWith('/qa-image/')) return next()
      const response = await redirect(
        new Request('http://localhost' + req.url, { method: req.method }),
      )
      res.writeHead(response.status, Object.fromEntries(response.headers))
      res.end()
    })
  }
  return { name: 'qa-image-preview', configureServer: setup, configurePreviewServer: setup }
}
