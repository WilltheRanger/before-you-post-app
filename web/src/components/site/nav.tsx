import * as React from 'react'
import { Dialog, RadioGroup } from 'radix-ui'
import { Menu, X } from 'lucide-react'
import { toast } from '@/lib/toast'
import { Link } from 'wouter'
import { Wordmark } from '@/components/brand/band'
import { Button } from '@/components/ui/button'
import { Reveal } from '@/components/site/reveal'
import { PrivacyLevel, type Level } from '@/components/product/privacy-level'
import { THEMES, useTheme, type Theme } from '@/lib/theme'
import { cn } from '@/lib/utils'
import { AccountMenu } from '@/components/account/account-menu'
import { logOut, useSession } from '@/lib/account'
import { useCloseOnBack } from '@/lib/close-on-back'
import { useOpening } from '@/lib/hash-location'
import { goTo, hearBack, keepPlace, takeKeyboard } from '@/lib/place'
import { readPrefs } from '@/lib/preferences'
import { useMedia } from '@/lib/use-media'

const LINKS = [
  ['How it works', '#how'],
  ['Screenshots', '#screenshots'],
  ['Privacy', '#privacy'],
  ['Limits', '#limits'],
] as const

// hash routing owns the URL, so in-page links go by id
function toSection(e: Event | React.MouseEvent, hash: string) {
  if ('ctrlKey' in e && (e.ctrlKey || e.metaKey || e.shiftKey)) return // in another tab
  e.preventDefault()
  const section = document.getElementById(hash.slice(1))
  if (!section) return
  goTo(section)
  takeKeyboard(section)
}

// home is the page that is open: its top
function toTop(e: React.MouseEvent) {
  e.preventDefault()
  goTo(document.body)
}

/*
  A floating bar of frosted glass, the page's one glass element (the owner asked for it): inset
  from the edges, a clear tint over a strong blur, a hairline and a soft shadow. It stays at the
  top while the page scrolls under it. The wordmark lines up with the page's content edge.
*/
/*
  Over a dark section (marked data-nav-dark) the bar takes the dark scheme, so its
  clear white glass never turns into a grey slab over navy (reviewer, Dec 20). It switches when the
  dark reaches the bar's middle line, checked once a frame while the page scrolls. The closing's
  edge slants (data-nav-dark="slant", 10.5vw across the page), so there it switches where
  the edge crosses the middle of the bar, halfway down the slant.
*/
const darkAt = new Map([[0, true]]) // by place, so that after Back it is right from its first frame. The page's top is dark
function useOverDark() {
  const [onDark, setOnDark] = React.useState(() => !!darkAt.get(history.state?.y ?? 0))
  React.useEffect(() => {
    let raf = 0
    const check = () => {
      raf = 0
      const bar = document.querySelector<HTMLElement>('[data-nav-bar]')
      if (!bar) return
      const r = bar.getBoundingClientRect()
      const mid = r.top + r.height / 2
      const dark = Array.from(document.querySelectorAll<HTMLElement>('[data-nav-dark]')).some((el) => {
        const b = el.getBoundingClientRect()
        const inset = el.dataset.navDark === 'slant' ? window.innerWidth * 0.0525 : 0
        return b.top + inset <= mid && b.bottom - inset >= mid
      })
      darkAt.set(scrollY, dark)
      setOnDark(dark)
    }
    const soon = () => {
      if (!raf) raf = requestAnimationFrame(check)
    }
    soon() // the page isn't at its place yet
    window.addEventListener('scroll', soon, { passive: true })
    window.addEventListener('resize', soon)
    const ro = new ResizeObserver(soon) // once a phone is turned, some parts get their new heights a frame later
    ro.observe(document.body)
    return () => {
      ro.disconnect()
      window.removeEventListener('scroll', soon)
      window.removeEventListener('resize', soon)
      cancelAnimationFrame(raf)
    }
  }, [])
  return onDark
}

export function SiteNav() {
  const [open, setOpen] = React.useState(false)
  const picked = React.useRef('') // a section, in the small menu
  useCloseOnBack(open, () => setOpen(false))
  React.useEffect(hearBack, [])
  React.useEffect(() => {
    if (!open) return
    const close = () => setOpen(false) // a browser's Back moves the page behind it
    window.addEventListener('popstate', close)
    return () => window.removeEventListener('popstate', close)
  }, [open])
  const wide = useMedia('(min-width: 64rem)')
  React.useEffect(() => {
    if (wide) setOpen(false) // the bar has it all
  }, [wide])
  const onDark = useOverDark()
  const session = useSession()
  const leaving = useOpening() // then the name calls the other page off, as any link to this one does
  return (
    // nothing of it may hear presses at the window's upper edge: what does is what Chrome keeps in place when a phone is turned
    <header className="pointer-events-none sticky top-0 z-40 px-3 pt-3 md:px-8">
      <div
        data-nav-bar
        className={cn(
          // three parts: the name, the page's sections in the middle, and what you can do on the right
          'pointer-events-auto mx-auto flex h-16 max-w-[1280px] items-center justify-between rounded-2xl bg-[var(--glass)] pl-3 pr-2 shadow-[var(--shadow-glass)] ring-1 ring-[var(--glass-edge)] backdrop-blur-2xl backdrop-saturate-180 md:pl-4 lg:grid lg:grid-cols-[1fr_auto_1fr] lg:pr-3',
          'transition-[background-color,box-shadow] duration-[var(--dur-menu)] ease-[var(--ease)]',
          onDark && 'scheme-night',
        )}
      >
        <Link href="/" onClick={leaving ? undefined : toTop} aria-label="Before You Post, home" className="-my-2.5 justify-self-start rounded-md py-2.5">
          <Wordmark />
        </Link>
        <nav aria-label="Main" className="hidden items-center gap-8 lg:flex">
          {LINKS.map(([label, href]) => (
            <a
              key={href}
              href={href}
              onClick={(e) => toSection(e, href)}
              className="nav-link text-body text-ink-1 hover:text-brand-ink"
            >
              {label}
            </a>
          ))}
        </nav>
        {/* logged out, "Log in" is the main button's quiet pair, not one more section (the owner, Dec 22);
            logged in, the account circle closes the row */}
        <div className="hidden items-center gap-2 justify-self-end lg:flex">
          {session ? null : <AccountMenu />}
          <Button asChild size="sm">
            <Link href="/check">Fix a photo</Link>
          </Button>
          {session ? <AccountMenu /> : null}
        </div>
        <Dialog.Root open={open} onOpenChange={setOpen}>
          <Dialog.Trigger asChild>
            <button className="grid size-11 place-items-center rounded-md text-ink-1 lg:hidden" aria-label="Open menu">
              <Menu className="size-6" strokeWidth={1.5} />
            </button>
          </Dialog.Trigger>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-[var(--overlay)] data-[state=open]:animate-[overlay-in_200ms_var(--ease)]" />
            <Dialog.Content
              className="fixed inset-x-0 top-0 z-50 max-h-dvh overflow-y-auto overscroll-contain rounded-b-2xl bg-page px-6 pb-8 pt-5 md:px-12 data-[state=open]:animate-[sheet-up_300ms_var(--ease)]"
              // from the last row Tab goes to the first, without scrolling there
              onFocus={(e) => e.target.matches(':focus-visible') && e.target.scrollIntoView({ block: 'nearest' })}
              onCloseAutoFocus={(e) => {
                // the keyboard goes along, instead of back to the button
                if (picked.current) toSection(e, picked.current)
                picked.current = ''
              }}
            >
              <div className="flex h-12 items-center justify-between">
                <Link
                  href="/"
                  onClick={(e) => {
                    setOpen(false)
                    if (!leaving) toTop(e)
                  }}
                  aria-label="Before You Post, home"
                  className="-my-2.5 rounded-md py-2.5"
                >
                  <Wordmark />
                </Link>
                <Dialog.Close className="-mr-1 grid size-11 place-items-center rounded-md text-ink-1 md:-mr-2" aria-label="Close menu">
                  <X className="size-6" strokeWidth={1.5} />
                </Dialog.Close>
              </div>
              <Dialog.Title className="sr-only">Menu</Dialog.Title>
              <Dialog.Description className="sr-only">Sections of this page</Dialog.Description>
              <ul className="mt-4 flex flex-col">
                {LINKS.map(([label, href]) => (
                  <li key={href}>
                    <a
                      href={href}
                      onClick={(e) => {
                        e.preventDefault()
                        picked.current = href
                        setOpen(false)
                      }}
                      className="flex h-12 items-center border-b border-hairline text-lead text-ink-1"
                    >
                      {label}
                    </a>
                  </li>
                ))}
              </ul>
              {/* the person's own pages, under the page's sections. The menu stays open until they are there */}
              <ul className="mt-6 flex flex-col">
                {session ? <MenuRow href="/photos">Saved photos</MenuRow> : null}
                <MenuRow href="/settings">Settings</MenuRow>
                {session ? (
                  <li>
                    <button
                      type="button"
                      onClick={() => {
                        setOpen(false)
                        logOut()
                        toast('Logged out')
                      }}
                      className="flex h-12 w-full items-center border-b border-hairline text-lead text-ink-2"
                    >
                      Log out
                    </button>
                  </li>
                ) : null}
              </ul>
              {session ? <p className="mt-3 truncate text-small text-ink-3">Logged in as {session.email}</p> : null}
              {/* the same pair as in a wide bar, side by side */}
              <div className="mt-8 flex gap-2">
                {session ? null : (
                  <Button asChild size="lg" variant="secondary" className="flex-1 bg-transparent px-4">
                    <Link href="/login">Log in</Link>
                  </Button>
                )}
                <Button asChild size="lg" className="flex-1 px-4">
                  <Link href="/check">Fix a photo</Link>
                </Button>
              </div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      </div>
    </header>
  )
}

function MenuRow({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <li>
      <Link href={href} className="flex h-12 items-center border-b border-hairline text-lead text-ink-1">
        {children}
      </Link>
    </li>
  )
}

/*
  The page ends on the hero's dusk turned upside down (option B "Dusk bookend", the owner's pick,
  Dec 20): the top edge rises 6 degrees like the hero's, the sky is amber along it and falls through
  rose and indigo to navy, which runs on into the footer, so the page opens and closes on the same
  evening. The closing ask sits on the sky: pick how hard the fix works, then go; the level rides
  along on the link, so the app opens on it. The colour bands lie parallel to the edge, as in the
  hero; the edge sits 10.45vw along the 174 degree gradient.
*/
const DUSK_FLIPPED = `linear-gradient(174deg, ${[
  'var(--dusk-glow) 0px',
  'var(--dusk-amber) 10.45vw',
  'var(--dusk-orange) calc(10.45vw + 40px)',
  'var(--dusk-rose) calc(10.45vw + 110px)',
  'var(--dusk-indigo) calc(10.45vw + 200px)',
  'var(--dusk-blue) calc(10.45vw + 400px)',
  'var(--dusk-navy) calc(10.45vw + 620px)',
].join(', ')})`

const FOOTER_LINKS: [string, string][] = [
  ['How it works', '#how'],
  ['Screenshots', '#screenshots'],
  ['Privacy', '#privacy'],
  ['Limits', '#limits'],
  ['Fix a photo', '#/check'],
  ['Saved photos', '#/photos'],
  ['Settings', '#/settings'],
  ['All app screens', '#/screens'],
]

let chosen: { level: Level; over: Level } | undefined // the level picked here, and the one in Settings at that time

export function SiteFooter() {
  // starts on the level picked in Settings, or after Back on the one picked here, unless Settings has another one since;
  // the link names a level only when it differs from the one in Settings
  const own = readPrefs().level
  const [level, setLevel] = React.useState(chosen?.over === own ? chosen.level : own)
  const pick = (next: Level) => {
    setLevel(next)
    chosen = { level: next, over: own }
  }
  return (
    <footer data-nav-dark="slant" className="scheme-night relative isolate overflow-hidden text-night-ink-2">
      <div
        aria-hidden
        // a little too long: at some widths the page ends on half a pixel, which would stay light
        className="grain absolute inset-x-0 -bottom-0.5 top-0 -z-10 [--grain:0.16] [clip-path:polygon(0_10.5vw,100%_0,100%_100%,0_100%)]"
        style={{ backgroundImage: DUSK_FLIPPED }}
      />
      <div className="mx-auto max-w-[1344px] px-6 pt-[calc(10.5vw+200px)] md:px-12">
        <Reveal data-stagger className="flex flex-col items-start gap-8">
          <h2 className="max-w-[44rem] text-[40px] font-semibold leading-[46px] tracking-[-0.025em] text-white md:text-[56px] md:leading-[60px]">
            Fix your next photo before it goes out
          </h2>
          <div className="flex w-full flex-col gap-3 sm:w-auto sm:flex-row sm:items-center">
            <PrivacyLevel value={level} onChange={pick} className="w-full sm:w-[264px]" />
            <Button asChild size="lg">
              <Link href={level === own ? '/check' : `/check?level=${level}`}>Fix a photo</Link>
            </Button>
          </div>
        </Reveal>
        <div className="mt-28 flex flex-col gap-6 border-t border-hairline pt-8 md:flex-row md:items-start md:justify-between">
          {/* each link is 44 px tall to tap (the words alone were 24); the row sits 10 px higher so the
              words stay where they were */}
          <ul className="-my-2.5 flex flex-wrap gap-x-7 sm:max-xl:max-w-[29rem]">
            {FOOTER_LINKS.map(([l, h]) => (
              <li key={l}>
                <a
                  href={h}
                  onClick={h.startsWith('#/') ? keepPlace : (e) => toSection(e, h)}
                  className="inline-flex h-11 items-center text-body text-night-ink-2 transition-colors duration-[var(--dur-press)] hover:text-night-ink-1"
                >
                  {l}
                </a>
              </li>
            ))}
          </ul>
          <ThemeSwitch />
        </div>
        <p className="mt-8 max-w-[64rem] pb-12 text-small text-night-ink-2">
          Built for ForgeHacks 2026. Map data © OpenStreetMap contributors, Overture Maps Foundation. The sample photos are AI-made, and the places,
          names and people in them are made up. Row photos from Unsplash by Josh, CardMapr.nl, Artem Beliaikin, Maksim
          Zinchenko, Haberdoedas, Laura Blanshard, Wells Baum, Megan Lee and Raychan, with the names on the pass and the
          tickets swapped.
        </p>
      </div>
      {/*
        The name, set as wide as the page and fading into the navy, so the page ends on it. Modelled
        on 21st.dev's wordmark footer (vilqor), without its status line. Its size follows the width
        (cqw: the name is 7 of its own font sizes wide), and it is only a picture of the name: the nav
        already says it.
      */}
      <Reveal aria-hidden margin="0px" className="foot-word pointer-events-none mx-auto max-w-[1344px] select-none px-6 @container md:px-12">
        <p
          className="whitespace-nowrap text-[length:calc(100cqw/7.01)] font-semibold leading-[0.8] tracking-[-0.045em]"
          style={{
            backgroundImage: 'linear-gradient(to bottom, rgb(246 249 252 / 0.2), rgb(246 249 252 / 0) 96%)',
            WebkitBackgroundClip: 'text',
            backgroundClip: 'text',
            color: 'transparent',
          }}
        >
          Before You Post
        </p>
      </Reveal>
    </footer>
  )
}

const THEME_LABEL: Record<Theme, string> = { light: 'Light', dark: 'Dark' }

/* Light or dark; light is the default. Dark mode is the same navy as this footer. */
function ThemeSwitch() {
  const [theme, setTheme] = useTheme()
  const last = React.useRef<{ x: number; y: number } | undefined>(undefined)
  return (
    <RadioGroup.Root
      value={theme}
      onValueChange={(v) => {
        setTheme(v as Theme, last.current)
        last.current = undefined
      }}
      onPointerDown={(e) => (last.current = { x: e.clientX, y: e.clientY })}
      aria-label="Theme"
      className="inline-flex self-start rounded-full p-1 shadow-[inset_0_0_0_1px_rgb(246_249_252/0.16)]"
    >
      {THEMES.map((t) => (
        <RadioGroup.Item
          key={t}
          value={t}
          className={
            'h-8 rounded-full px-3.5 text-small text-night-ink-2 outline-none transition-colors duration-[var(--dur-press)] ease-[var(--ease)] ' +
            'hover:text-night-ink-1 focus-visible:shadow-[0_0_0_2px_var(--focus)] data-[state=checked]:bg-[rgb(246_249_252/0.12)] data-[state=checked]:text-night-ink-1'
          }
        >
          {THEME_LABEL[t]}
        </RadioGroup.Item>
      ))}
    </RadioGroup.Root>
  )
}
