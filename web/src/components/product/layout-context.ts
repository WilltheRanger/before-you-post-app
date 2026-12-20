import * as React from 'react'

/* True inside a phone-sized layout: the live page on a phone, or a phone frame on the landing and /screens. */
export const CompactContext = React.createContext(false)

/* True on the live /check page, where the step's title is the page's one h1. The phone frames on the
   landing and /screens keep h2s under their own page heading. */
export const PageHeadingContext = React.createContext(false)
