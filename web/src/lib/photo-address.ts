import { navigate } from './hash-location.ts'

/*
  An open saved photo has an address of its own, one step after the wall of photos. So going back closes it, on any
  device, and loading the page again leaves it open.
*/
export function openPhoto(id: string, another = false) {
  // The wall stays put behind the photo. A browser that put it back would sometimes do so after we had moved it to the
  // photo that was open last.
  if (!another) history.scrollRestoration = 'manual'
  navigate(`/photos?photo=${id}`, { replace: another, state: another ? history.state : { wall: true } })
  history.scrollRestoration = 'auto'
}

export function closePhoto() {
  const wall = history.state?.wall // it was opened from there, which is one step back
  navigate('/photos', { replace: true })
  if (wall) history.back()
}
