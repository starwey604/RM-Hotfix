import { readFileSync, writeFileSync } from 'node:fs'
const output = 'dist/client/'
const images = JSON.parse(readFileSync(output + 'data/index.json', 'utf8')).diagrams
const code = readFileSync('qa-redirect.mjs', 'utf8')
writeFileSync(
  output + '_worker.js',
  code +
    '\nconst redirect=resolver(' +
    JSON.stringify(images) +
    ')\n' +
    'export default {fetch(request,env){return new URL(request.url).pathname.startsWith("/qa-image/") ? redirect(request) : env.ASSETS.fetch(request)}}\n',
)
writeFileSync(
  output + '_routes.json',
  JSON.stringify({ version: 1, include: ['/qa-image/*'], exclude: [] }),
)
