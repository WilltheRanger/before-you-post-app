import * as React from 'react'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { ResponsiveSheet } from '@/components/ui/sheet'
import { Switch } from '@/components/ui/switch'
import { capabilities, type Capabilities } from '@/worker/transport'
import type { Check } from '@/worker/protocol'

export function Setting({
  title,
  checked,
  onChange,
}: {
  title: string
  checked: boolean
  onChange: (v: boolean) => void
}) {
  const id = React.useId()
  return (
    <div className="flex min-h-11 items-center justify-between gap-3">
      <label className="flex-1 cursor-pointer text-body text-ink-1" htmlFor={id}>
        {title}
      </label>
      <Switch id={id} checked={checked} onCheckedChange={onChange} />
    </div>
  )
}

export function Agreement({
  children,
  checked,
  onChange,
}: {
  children: React.ReactNode
  checked: boolean
  onChange: (v: boolean) => void
}) {
  return (
    <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg bg-raised px-4 py-3">
      <Checkbox checked={checked} onCheckedChange={(v) => onChange(v === true)} />
      <span className="text-body text-ink-1">{children}</span>
    </label>
  )
}

export function MapCredits() {
  return (
    <p className="text-small text-ink-3">
      Map data from{' '}
      <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer" className="underline">
        © OpenStreetMap contributors
      </a>
      ,{' '}
      <a href="https://overturemaps.org/attribution/" target="_blank" rel="noreferrer" className="underline">
        Overture Maps
      </a>{' '}
      and Google Maps
    </p>
  )
}

export function CheckConsent({ close, submit }: { close: () => void; submit: (input: Check) => void }) {
  const [config, setConfig] = React.useState<Capabilities | null>()
  const [nano, setNano] = React.useState(false)
  const [geo, setGeo] = React.useState(false)
  const [deep, setDeep] = React.useState(false)
  const [consent, agree] = React.useState(false)
  const [editConsent, allowEdit] = React.useState(false)
  React.useEffect(() => {
    let active = true
    capabilities()
      .then((data) => {
        if (active) setConfig(data)
      })
      .catch(() => {
        if (active) setConfig(null)
      })
    return () => {
      active = false
    }
  }, [])
  const unavailable = config === null || !!(config?.turnstile && !import.meta.env.VITE_TURNSTILE_SITE_KEY)
  const edit = nano || geo
  return (
    <ResponsiveSheet
      open
      onOpenChange={(open) => {
        if (!open) close()
      }}
      title={unavailable ? 'Online check unavailable' : 'Check this copy online?'}
      description={
        unavailable
          ? 'Your copy is still on this device. You can review it and save it here.'
          : 'Your original stays here. We compare your current location with where the photo was taken first.'
      }
    >
      {unavailable ? (
        <Button className="w-full" size="tall" onClick={close}>
          Back to my copy
        </Button>
      ) : !config ? (
        <p role="status" className="text-body text-ink-2">
          Checking availability…
        </p>
      ) : (
        <div className="flex max-h-[62dvh] flex-col gap-4 overflow-auto overscroll-contain">
          {config.fake ? (
            <p className="text-body font-medium text-ink-1">
              Test server only. This run won’t give a real verdict.
            </p>
          ) : null}
          <p className="text-body text-ink-2">
            The server gets the edited JPEG, visible text and a rounded location. It may check the copy twice with
            AI and look up names with Google and other map services. We keep counts and use a photo fingerprint to
            limit repeats for seven days.
          </p>
          {(config.nano || config.geo || config.deep) && (
            <div>
              {config.nano && (
                <Setting title="Blend one edit into its background" checked={nano} onChange={setNano} />
              )}
              {config.geo && <Setting title="Weaken visual location clues" checked={geo} onChange={setGeo} />}
              {config.deep && <Setting title="Also try a web search" checked={deep} onChange={setDeep} />}
            </div>
          )}
          <div className="flex flex-col gap-2">
            <Agreement checked={consent} onChange={agree}>
              I agree to send the edited copy and use my location for this check
            </Agreement>
            {edit && (
              <Agreement checked={editConsent} onChange={allowEdit}>
                {nano
                  ? 'I allow server edits and a prefilled crop to go to Google’s image editor'
                  : 'I allow the server to adjust fine detail in my copy'}
              </Agreement>
            )}
          </div>
          {!config.fake && <MapCredits />}
          <Button
            disabled={!consent || (edit && !editConsent)}
            size="tall"
            onClick={() =>
              submit({
                type: 'check',
                consent,
                editConsent,
                options: { nano, geo, deep },
              })
            }
          >
            {config.fake ? 'Run test check' : 'Check my copy'}
          </Button>
          <Button variant="ghost" onClick={close}>
            Keep on this device
          </Button>
        </div>
      )}
    </ResponsiveSheet>
  )
}
