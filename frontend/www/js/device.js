// GPS: Capacitor Geolocation on Android, browser geolocation elsewhere.
export async function getPosition() {
  const Geo = window.Capacitor?.isNativePlatform?.() && window.Capacitor.Plugins?.Geolocation;
  if (Geo) {
    const perm = await Geo.requestPermissions();
    if (perm.location !== "granted" && perm.coarseLocation !== "granted") throw new Error("Location permission denied.");
    const p = await Geo.getCurrentPosition({ enableHighAccuracy: true, timeout: 15000 });
    return { latitude: p.coords.latitude, longitude: p.coords.longitude };
  }
  if (!navigator.geolocation) throw new Error("GPS is not available on this device.");
  return new Promise((resolve, reject) =>
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ latitude: p.coords.latitude, longitude: p.coords.longitude }),
      (e) => reject(new Error(e.code === 1 ? "Location permission denied." : "Could not get your location.")),
      { enableHighAccuracy: true, timeout: 15000 }));
}
