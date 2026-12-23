/*
  A file dropped where nothing takes it would open in the tab, in place of the page and of the photo being fixed on
  it. photo-drop.tsx is asked after this, and takes the photo where it is shown.
*/
export function refuseFiles(e: DragEvent) {
  if (!e.dataTransfer?.types.includes('Files')) return
  e.preventDefault()
  e.dataTransfer.dropEffect = 'none'
}
