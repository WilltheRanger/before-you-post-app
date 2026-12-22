# 21st.dev board

The kit puts 21st.dev first for every slot. During the build it could not be reached: the 21st.dev MCP was not connected, `API_KEY_21ST` was not set, and the network policy blocked 21st.dev, ui.shadcn.com and magicui.design. So no candidates were fetched and nothing here was picked from 21st.dev. The owner opened the three hosts on Dec 20, after the build; the sweep below has not been run yet.

This file keeps the sweep plan so the next session with access can run it and compare.

| Slot | Queries to run | Used now | Why |
|---|---|---|---|
| Nav | "minimal nav one button", "marketing header mobile menu" | hand-built + Radix Dialog menu | blocked |
| Hero | "split hero product phones", "hero device mockup overflow" | hand-built after signal.org | blocked; the composition is Signal's, measured |
| Image compare | "before after slider", "image comparison", "compare slider keyboard" | Radix Slider handle + hand layout | blocked; needs keyboard and screen reader support, which Radix Slider gives |
| Feature panels | "alternating feature section", "feature split rounded panel" | hand-built grid | blocked |
| Accordion / FAQ | "faq accordion minimal" | Radix Accordion | blocked; Radix is what shadcn's accordion wraps |
| Steps / progress | "step list loader", "progress steps vertical" | hand-built `StepList`; since Dec 22 `StepBar`, after sean0205's Segmented Progress Questionnaire | blocked, then open on Dec 22 |
| Drawer / sheet | "bottom sheet mobile" | Vaul (phones) + Radix Dialog (desktop) | blocked; Vaul is shadcn's drawer |
| Toast | "toast minimal" | Sonner | blocked; Sonner is shadcn's toast |
| Footer | "dark footer columns" | hand-built | blocked |

Product-specific parts (verdict chip, band mark and dial, clue outlines, the scan loop) are hand-built on purpose: they are the product, not generic blocks.
