import { createHash } from 'node:crypto'

/*
  What the browser lets the built page load and talk to (its Content Security Policy). People's photos
  pass through this page, so it may talk to our own server and to Cloudflare's robot check, and to
  nobody else: a package that turned bad couldn't simply send a photo somewhere.

  vite.config.ts writes it into index.html, because only the build knows the server's address. A page
  can't say who may frame it, and a worker doesn't follow the page's policy: both are in public/_headers.
*/
const ROBOT_CHECK = 'https://challenges.cloudflare.com' // Turnstile: its script, and the frame it draws

// A script in the page itself may run exactly as index.html has it. For a browser every line ends in \n.
const own = (html: string) =>
  [...html.matchAll(/<script>([^]*?)<\/script>/g)].map(
    ([, code]) => `'sha256-${createHash('sha256').update(code.replaceAll('\r\n', '\n')).digest('base64')}'`,
  )

export function contentPolicy(api: string, html = '') {
  // '/' is the address the page itself came from
  const server = /^https?:/i.test(api) ? ` ${new URL(api).origin}` : ''
  return Object.entries({
    'default-src': "'self'",
    'connect-src': `'self'${server} data:`, // the fixed photo arrives as a data: address and is read from it
    'script-src': ["'self'", ROBOT_CHECK, ...own(html)].join(' '),
    'frame-src': ROBOT_CHECK,
    'img-src': "'self' blob: data:",
    'style-src': "'self' 'unsafe-inline'", // messages, dialogs and the landing add style tags of their own
    'object-src': "'none'",
    'base-uri': "'none'",
    'form-action': "'none'",
  })
    .map((directive) => directive.join(' '))
    .join('; ')
}
