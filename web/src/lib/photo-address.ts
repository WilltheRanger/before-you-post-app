import { navigate } from './hash-location.ts'

/*
  An open saved photo has an address of its own, one step after the wall of photos. So going back closes it, on any
  device, and loading the page again leaves it open.
*/
export function openPhoto(id: string, another = false) {
  navigate(`/photos?photo=${id}`, { replace: another, state: another ? history.state : { wall: true } })
}

export function closePhoto() {
  const wall = history.state?.wall // it was opened from there, which is one step back
  navigate('/photos', { replace: true })
  if (wall) history.back()
}
