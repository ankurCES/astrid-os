// Films with three.js that look filmed. Each picture is the mean of many exposures: in each one the lens, the shutter, the point and the light stand a little differently. That gives depth of field, motion blur, soft shadows and smooth edges, all real ones.
// Meters, seconds, y is up, the front of a thing looks to +z. How it is used stands in ../SKILL.md and above each function
import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { EXRLoader } from 'three/addons/loaders/EXRLoader.js'
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js'
import { SVGLoader } from 'three/addons/loaders/SVGLoader.js'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import { mergeVertices, toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js'
import { SURFACE, KINDS } from './surface.js'
export { THREE }
const V = THREE.Vector3, rad = THREE.MathUtils.degToRad, PI = Math.PI, v3 = p => p instanceof V ? p.clone() : p?.isObject3D ? p.getWorldPosition(new V()) : Array.isArray(p) ? new V(...p) : new V(0, 0, 0)

// ---- time
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a, b, k) => Array.isArray(a) ? a.map((x, i) => mix(x, b[i], k)) : a + (b - a) * k
const WAYS = {
  linear: k => k, smooth: k => k * k * (3 - 2 * k), both: k => k * k * k * (k * (k * 6 - 15) + 10), out: k => 1 - (1 - k) ** 3, into: k => k ** 3, fall: k => k * k, rise: k => 1 - (1 - k) ** 2, hold: k => k < 1 ? 0 : 1,
  over: k => 1 + 2.2 * (k - 1) ** 3 + 1.2 * (k - 1) ** 2, spring: k => k >= 1 ? 1 : 1 - Math.exp(-6 * k) * Math.cos(11 * k), bounce: k => { for (const [a, b, c] of [[1 / 2.75, 0, 0], [2 / 2.75, 1.5 / 2.75, .75], [2.5 / 2.75, 2.25 / 2.75, .9375], [9, 2.625 / 2.75, .984375]]) if (k < a) return 7.5625 * (k - b) ** 2 + c; return 1 }
}
/** keys(t, [0, 1], [.5, 3, 'out'], [2, 0]): the value at t. The word says how that key is reached: linear smooth both out into fall rise over spring bounce hold. Values may be lists */
export function keys(t, ...k) { if (t <= k[0][0]) return k[0][1]; for (let i = 1; i < k.length; i++) if (t < k[i][0]) return mix(k[i - 1][1], k[i][1], WAYS[k[i][2] || 'smooth']((t - k[i - 1][0]) / (k[i][0] - k[i - 1][0]))); return k.at(-1)[1] }
/** part(t, 1, 2.5, 'out'): 0 before 1 s, 1 after 2.5 s, in between on that way */
export const part = (t, a, b, way = 'smooth') => WAYS[way](clamp((t - a) / (b - a)))
/** drop(t, .5, .6): how high above its place a thing is that was let go .5 m above it and gives back .6 of its speed, t seconds later. 0 when it lies. Exactly as gravity does it: ball.position.y = r + drop(t - 1, .5, .6) */
export function drop(t, h, back = .6, g = 9.81) { let v = 0, y = h; for (let i = 0; i < 12; i++) { const d = (v + Math.sqrt(v * v + 2 * g * y)) / g; if (t < d) return y + v * t - g * t * t / 2; t -= d; v = Math.sqrt(v * v + 2 * g * y) * back; y = 0; if (v < .05) return 0 } return 0 }
const hash = n => { n = Math.sin(n * 127.1 + 311.7) * 43758.5453; return n - Math.floor(n) }
/** noise(t, seed): -1 to 1, wanders softly, about once a second */
export function noise(t, seed = 0) { const i = Math.floor(t), f = t - i; return mix(hash(i + seed * 57), hash(i + 1 + seed * 57), WAYS.both(f)) * 2 - 1 }
/** chance(7): a list of numbers 0 to 1 that is the same each time. const r = chance(7); r(), r(), ... */
export const chance = (s = 1) => () => { s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296 }

// ---- three.js, a little changed: what shines from far away is sampled with shadows for rough things and looked up for smooth ones
const C = THREE.ShaderChunk, swap = (n, ...l) => { for (const [a, b] of l) { if (!C[n].includes(a)) throw Error(`three.js is another one than this kit was made for: ${n}`); C[n] = C[n].replaceAll(a, b) } }
swap('lights_physical_pars_fragment', ['void RE_Direct_Physical(', 'float reelKeep = 1., reelCoat = 1.;\nfloat reelSmooth( float r ) { return 1. - smoothstep( .18, .45, r ); }\nvoid RE_Direct_Physical('], ['reflectedLight.directSpecular += irradiance * specularBRDF', 'reflectedLight.directSpecular += reelKeep * irradiance * specularBRDF'], ['clearcoatSpecularDirect += ccIrradiance', 'clearcoatSpecularDirect += reelCoat * ccIrradiance'])
swap('lights_fragment_begin', ['DirectionalLight directionalLight;', `DirectionalLight directionalLight;
	#ifdef STANDARD
		reelKeep = 1. - reelSmooth( material.roughness );
		#ifdef USE_CLEARCOAT
			reelCoat = 1. - reelSmooth( material.clearcoatRoughness );
		#endif
	#endif`])
swap('lights_fragment_maps', ['irradiance += getIBLIrradiance( geometryNormal );', 'irradiance += .06 * getIBLIrradiance( geometryNormal );'], ['radiance += iblRadiance;', `#ifdef REEL_MIRROR
		iblRadiance = texture2D( reelMirror, vReelMirror.xy / vReelMirror.w ).rgb;
		radiance += iblRadiance;
	#else
		radiance += iblRadiance * reelSmooth( material.roughness );
	#endif`], ['clearcoatRadiance += getIBLRadiance( geometryViewDir, geometryClearcoatNormal, material.clearcoatRoughness );', 'clearcoatRadiance += reelSmooth( material.clearcoatRoughness ) * getIBLRadiance( geometryViewDir, geometryClearcoatNormal, material.clearcoatRoughness );'])

// ---- what is far away: a picture of all directions, 512 x 256, row 0 is straight down
const WIDE = 512, HIGH = 256, hex = c => new THREE.Color(c), warm = k => { k /= 100; const c = x => clamp(x / 255); return new THREE.Color().setRGB(k <= 66 ? 1 : c(329.7 * (k - 60) ** -.1332), k <= 66 ? c(99.47 * Math.log(k) - 161.1) : c(288.1 * (k - 60) ** -.0755), k >= 66 ? 1 : k <= 19 ? 0 : c(138.5 * Math.log(k - 10) - 305), THREE.SRGBColorSpace) }
function paint(f, w = WIDE) { const h = w / 2, d = new Float32Array(w * h * 4), at = new V(); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const p = ((x + .5) / w - .5) * 2 * PI, e = ((y + .5) / h - .5) * PI; at.set(Math.cos(p) * Math.cos(e), Math.sin(e), Math.sin(p) * Math.cos(e)); d.set([...f(at, e), 1], (y * w + x) * 4) } return d }
const way = (around, above) => new V(Math.sin(rad(around)) * Math.cos(rad(above)), Math.sin(rad(above)), Math.cos(rad(around)) * Math.cos(rad(above)))
/** A soft box as a photographer hangs it: [around, above, wide, high (degrees), strength, color, soft edge] */
function boxes(base, l) {
  const s = l.map(([a, e, w, h, k, c = '#fff', soft = .25]) => { const z = way(a, e), x = new V(0, 1, 0).cross(z).normalize(), y = z.clone().cross(x), q = typeof c == 'number' ? warm(c) : hex(c); return { z, x, y, w: Math.tan(rad(w / 2)), h: Math.tan(rad(h / 2)), c: [q.r * k, q.g * k, q.b * k], soft } })
  return paint((d, e) => { const o = base(e); for (const b of s) { const z = d.dot(b.z); if (z <= .02) continue; const u = Math.abs(d.dot(b.x) / z / b.w), v = Math.abs(d.dot(b.y) / z / b.h), k = WAYS.smooth(clamp((1 - u) / b.soft)) * WAYS.smooth(clamp((1 - v) / b.soft)) * (1.15 - .3 * Math.hypot(u, v)); for (let i = 0; i < 3; i++) o[i] += b.c[i] * k } return o })
}
const gray = (a, b) => e => { const k = mix(a, b, Math.sin(e) * .5 + .5); return [k, k, k * 1.03] }
function sky(around, above, { sun = 60, disc = 1.2, top = '#2c5fa8', edge = '#bcd3e6', ground = '#5c564c', glow = '#ffe2b8', k = 1, light = '#fff3dc' }, wide) {
  const s = way(around, above), [t, h, g, w, l] = [top, edge, ground, glow, light].map(hex), c = new THREE.Color()
  return paint((d, e) => { const up = Math.sin(e), near = Math.max(0, d.dot(s)); if (up < 0) c.copy(h).lerp(g, clamp(-up * 9)); else c.copy(h).lerp(t, up ** .45); const o = [c.r * k, c.g * k, c.b * k], halo = (.35 * near ** 8 + .9 * near ** 120) * k, a = Math.acos(Math.min(1, near)) * 180 / PI, q = sun * (1 - WAYS.smooth(clamp((a - disc) / .6))); return [o[0] + w.r * halo + l.r * q, o[1] + w.g * halo + l.g * q, o[2] + w.b * halo + l.b * q] }, wide)
}
const WORLDS = {        // the key stands to the left of the camera unless turned
  studio: () => boxes(gray(.05, .22), [[-52, 42, 44, 40, 20, 5600], [74, 12, 14, 74, 5, 6500], [165, 46, 70, 20, 8, 6000]]),
  soft: () => boxes(gray(.3, .6), [[-42, 52, 80, 66, 4.5, 5800, .7], [120, 20, 60, 60, .8, 6500, .8]]),
  dark: () => boxes(gray(.004, .012), [[-78, 22, 9, 88, 26, 5400], [84, 16, 7, 90, 18, 7000], [180, 55, 60, 9, 16, 6500]]),
  window: () => boxes(gray(.05, .11), [[-72, 24, 34, 46, 17, 6200, .06], [-112, 24, 26, 46, 13, 6200, .06], [95, 5, 90, 60, .25, 3600, .8]]),
  day: w => sky(-45, 48, { sun: 900 }, w), cloudy: w => sky(-45, 50, { sun: 0, top: '#aeb9c4', edge: '#dfe5ea', ground: '#6a675f', k: 1.5 }, w),
  sunset: w => sky(-62, 9, { sun: 420, top: '#27406b', edge: '#e9a765', ground: '#2e2320', glow: '#ffb060', light: '#ffbe80', k: .7 }, w), night: w => sky(-40, 42, { sun: 26, top: '#060b1c', edge: '#14213d', ground: '#05070c', glow: '#7f9cd8', light: '#a8c0ff', k: .5 }, w)
}
const halton = (i, b) => { let f = 1, r = 0; while (i) { f /= b; r += f * (i % b); i = Math.floor(i / b) } return r }, R2 = i => [(.5 + i * .7548776662466927) % 1, (.5 + i * .5698402909980532) % 1]
const shuffled = (n, seed) => { const a = [...Array(n).keys()], r = chance(seed); for (let i = n - 1; i; i--) { const j = Math.floor(r() * (i + 1));[a[i], a[j]] = [a[j], a[i]] } return a }
const disc = ([u, v]) => { const r = Math.sqrt(u), a = 2 * PI * v; return [r * Math.cos(a), r * Math.sin(a)] }
/** n directions of light with their color, more of them where it is bright */
function rays(d, n) {
  const w = 128, h = 64, k = WIDE / w, c = new Float32Array(w * h * 3), m = new Float32Array(w * h); let all = 0
  for (let y = 0; y < h; y++) { const area = Math.cos(((y + .5) / h - .5) * PI) * 2 * PI * PI / (w * h); for (let x = 0; x < w; x++) { const o = [0, 0, 0]; for (let j = 0; j < k; j++) for (let i = 0; i < k; i++) for (let q = 0; q < 3; q++) o[q] += d[((y * k + j) * WIDE + x * k + i) * 4 + q] / k / k; const at = y * w + x; c.set(o, at * 3); all += m[at] = (o[0] * .2126 + o[1] * .7152 + o[2] * .0722) * area } }
  const rows = Array(h).fill(0); m.forEach((v, i) => rows[Math.floor(i / w)] += v); const find = (l, u) => { let s = 0; for (let i = 0; i < l.length; i++) { if (u <= s + l[i] || i == l.length - 1) return [i, l[i] ? clamp((u - s) / l[i]) : .5]; s += l[i] } }
  return Array.from({ length: n }, (_, i) => { const [y, fy] = find(rows, (i + .5) / n * all), [x, fx] = find([...m.slice(y * w, y * w + w)], halton(i + 1, 2) * rows[y]), at = y * w + x, l = c[at * 3] * .2126 + c[at * 3 + 1] * .7152 + c[at * 3 + 2] * .0722, p = ((x + fx) / w - .5) * 2 * PI, e = ((y + fy) / h - .5) * PI; return { to: new V(Math.cos(p) * Math.cos(e), Math.sin(e), Math.sin(p) * Math.cos(e)), c: l ? [0, 1, 2].map(q => c[at * 3 + q] / l * all) : [0, 0, 0] } })
}

// ---- the last step: bloom, color, grain
const quad = (frag, uniforms, o = {}) => new THREE.ShaderMaterial({ uniforms, depthTest: false, depthWrite: false, vertexShader: 'varying vec2 u; void main() { u = uv; gl_Position = vec4( position.xy, 0., 1. ); }', fragmentShader: 'varying vec2 u;\n' + frag, ...o })
const TEX = 'uniform sampler2D a; ', DOWN = TEX + 'uniform vec2 px; void main() { vec3 c = vec3( 0. ); for ( int y = -1; y < 2; y ++ ) for ( int x = -1; x < 2; x ++ ) c += texture2D( a, u + vec2( x, y ) * px ).rgb * ( x == 0 ? 2. : 1. ) * ( y == 0 ? 2. : 1. ) / 16.; gl_FragColor = vec4( min( c, 200. ), 1. ); }'
const LAST = `#include <common>
#include <tonemapping_pars_fragment>
uniform sampler2D a, b; uniform float n, bloom, contrast, sat, grain, vign, fringe, seed, fade; uniform vec3 gain, shadows, lights; uniform vec2 size;
vec3 pic( vec2 p ) { return texture2D( a, p ).rgb / n; }
float h( vec2 p ) { vec3 q = fract( vec3( p.xyx ) * .1031 ); q += dot( q, q.yzx + 33.33 ); return fract( ( q.x + q.y ) * q.z ); }
void main() {
	vec2 d = u - .5; vec3 c = fringe > 0. ? vec3( pic( u + d * fringe ).r, pic( u ).g, pic( u - d * fringe ).b ) : pic( u );
	c = mix( c, texture2D( b, u ).rgb, bloom ) * gain; float r = length( d * vec2( size.x / size.y, 1. ) ) ; c *= mix( 1., 1. / pow( 1. + r * r * .9, 2. ), vign );
	c = AgXToneMapping( c ); c = mix( c * 12.92, 1.055 * pow( max( c, 0. ), vec3( 1. / 2.4 ) ) - .055, step( .0031308, c ) );
	c = mix( c, c * c * ( 3. - 2. * c ), contrast ); float l = dot( c, vec3( .2126, .7152, .0722 ) ); c = mix( vec3( l ), c, sat ); c += shadows * ( 1. - l ) * ( 1. - l ) + lights * l * l;
	vec2 g = gl_FragCoord.xy + seed * vec2( 37.2, 17.7 ); c += ( h( g ) + h( g + 91.7 ) - 1. ) * mix( .004, grain, 1. - abs( 2. * l - .9 ) * .6 ); gl_FragColor = vec4( clamp( c * fade, 0., 1. ), 1. );
}`

/** const f = await film({ seconds: 6, fps: 24, size: [1920, 1080], samples: 48 }). More samples for strong blur or soft shadows, 24 to 96 */
export async function film({ seconds = 6, fps = 24, size = [1920, 1080], samples = 48, shutter = .5, shadow = 2048, ...rest } = {}) {
  const q = new URLSearchParams(location.search); fps = +q.get('fps') || fps; const N = +q.get('samples') || (q.get('draft') ? Math.min(12, samples) : samples), [W, H] = [innerWidth, innerHeight], f = { seconds, fps, size, THREE, t: 0 }
  const gl = new THREE.WebGLRenderer({ antialias: false, powerPreference: 'high-performance' }); gl.setPixelRatio(1); gl.setSize(W, H); gl.domElement.style.cssText = 'position:fixed;inset:0;z-index:-1'; document.documentElement.append(gl.domElement); document.documentElement.style.background = '#000'; gl.autoClear = false; gl.outputColorSpace = THREE.LinearSRGBColorSpace; gl.toneMapping = THREE.NoToneMapping; gl.shadowMap.enabled = true; gl.shadowMap.type = THREE.PCFShadowMap; if (!gl.extensions.has('EXT_float_blend') || !gl.extensions.has('EXT_color_buffer_float')) throw Error('this graphics chip cannot add exposures')
  const scene = f.scene = new THREE.Scene(), cam = f.cam = new THREE.PerspectiveCamera(40, W / H, .01, 2000), two = new THREE.PerspectiveCamera(), flat = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1), full = new THREE.Mesh(new THREE.PlaneGeometry(2, 2)); full.frustumCulled = false
  const buf = (w, h, type, o = {}) => new THREE.WebGLRenderTarget(w, h, { type, depthBuffer: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, ...o }), one = buf(W, H, THREE.HalfFloatType, { depthBuffer: true }), sum = buf(W, H, THREE.FloatType, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter })
  const steps = []; for (let w = W, h = H, i = 0; i < 7 && h > 12; i++) { w = Math.ceil(w / 2); h = Math.ceil(h / 2); steps.push(buf(w, h, THREE.HalfFloatType)) }
  const add = quad(TEX + 'void main() { vec3 c = texture2D( a, u ).rgb; gl_FragColor = vec4( c == c ? min( c, 60. ) : vec3( 0. ), 1. ); }', { a: { value: one.texture } }, { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, transparent: true }), down = quad(DOWN, { a: { value: null }, px: { value: new THREE.Vector2() } }), up = quad(DOWN, { a: { value: null }, px: { value: new THREE.Vector2() } }, { blending: THREE.CustomBlending, blendSrc: THREE.ConstantAlphaFactor, blendDst: THREE.OneMinusConstantAlphaFactor, blendAlpha: .62, transparent: true })
  const last = quad(LAST, { a: { value: sum.texture }, b: { value: steps[0].texture }, toneMappingExposure: { value: 1.1 }, n: { value: N }, bloom: { value: .018 }, contrast: { value: .45 }, sat: { value: 1.08 }, grain: { value: .016 }, vign: { value: .5 }, fringe: { value: .0003 }, seed: { value: 0 }, fade: { value: 1 }, gain: { value: new V(1, 1, 1) }, shadows: { value: new V() }, lights: { value: new V() }, size: { value: new THREE.Vector2(W, H) } })
  const draw = (m, to, clear) => { full.material = m; gl.setRenderTarget(to); if (clear) { gl.setClearColor(0, 0); gl.clear() } gl.render(full, flat) }

  // ---- light
  const KEYS = 2, sun = Array.from({ length: KEYS }, () => { const l = new THREE.DirectionalLight(0xffffff, 1); l.castShadow = true; l.shadow.mapSize.set(shadow, shadow); l.shadow.radius = 2; scene.add(l, l.target); return l }), bounce = new THREE.HemisphereLight(0, 0, 0); scene.add(bounce); const pmrem = new THREE.PMREMGenerator(gl), lamps = []; let world
  /** await f.world('studio', { strength: 1, turn: 0, back: '#15171c' }): all light from far away. studio soft dark window day cloudy sunset night, or a file beside the page (.hdr .exr), or '/light/forest.exr' (city courtyard forest interior night studio sunrise sunset, when Blender is there), or boxes: [[around, above, wide, high, strength, color or kelvin]]. back: a color, 'see' (one sees it, blur: .3) or nothing (black). later: true gives it back for shot({ world }) */
  f.world = async (name = 'studio', { strength = 1, turn = 0, back = null, blur = 0, later = false, fill = .004 } = {}) => {
    let d, see = null
    const roll = (d, w) => { if (!turn) return d; const s = d.slice(), by = Math.round(turn / 360 * w); for (let y = 0; y < w / 2; y++) for (let x = 0; x < w; x++) { const a = (y * w + ((x + by) % w + w) % w) * 4; d.set(s.subarray(a, a + 4), (y * w + x) * 4) } return d }
    if (Array.isArray(name)) d = boxes(() => [fill, fill, fill], name)
    else if (WORLDS[name]) { d = WORLDS[name](); if (back == 'see' && /^w/.test(WORLDS[name])) see = [WORLDS[name](2048), 2048] }
    else {
      const L = /exr$/i.test(name) ? EXRLoader : /hdr$/i.test(name) ? HDRLoader : null; if (!L) throw Error(`there is no world ${name}. There are: ${Object.keys(WORLDS).join(' ')}, and files ending with .hdr or .exr`); const t = await new L().setDataType(THREE.FloatType).loadAsync(name), { width: w, data: s } = t.image, h = w >> 1, n = s.length / w / t.image.height, sx = Math.max(1, Math.floor(w / WIDE)); if (t.image.height != h) throw Error(`${name} is no picture of all directions: it has to be twice as wide as high`)
      const all = new Float32Array(w * h * 4).fill(1); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let q = 0; q < 3; q++) all[(y * w + x) * 4 + q] = s[((t.flipY ? h - 1 - y : y) * w + x) * n + q]
      d = new Float32Array(WIDE * HIGH * 4).fill(1); for (let y = 0; y < HIGH; y++) for (let x = 0; x < WIDE; x++) for (let q = 0; q < 3; q++) { let o = 0; for (let j = 0; j < sx; j++) for (let i = 0; i < sx; i++) o += all[(Math.min(h - 1, Math.floor(y / HIGH * h) + j) * w + Math.min(w - 1, Math.floor(x / WIDE * w) + i)) * 4 + q]; d[(y * WIDE + x) * 4 + q] = o / sx / sx }
      if (back == 'see') see = [all, w]
    }
    roll(d, WIDE)
    // the brightest side of a thing gets 3 from any world, as a photographer would set it: a gray card comes out gray. Night and dark stay below
    const r = rays(d, N * KEYS), many = rays(d, 512), lit = l => Math.max(...[...Array(26).keys()].map(i => way(i * 45, i < 8 ? 0 : i < 16 ? 35 : i < 24 ? 65 : 90)).map(n => l.reduce((s, x) => s + (x.c[0] * .2126 + x.c[1] * .7152 + x.c[2] * .0722) * Math.max(0, x.to.dot(n)), 0) / l.length)), k = strength * 3 * ({ dark: .6, night: .12, sunset: .8 }[name] || 1) / lit(many)
    for (let i = 0; i < d.length; i++) if (i % 4 < 3) d[i] *= k; r.forEach(x => { x.c = x.c.map(c => c * k) })
    const picture = (d, w) => { const t = new THREE.DataTexture(d, w, w / 2, THREE.RGBAFormat, THREE.FloatType); t.mapping = THREE.EquirectangularReflectionMapping; t.minFilter = t.magFilter = THREE.LinearFilter; t.wrapS = THREE.RepeatWrapping; t.needsUpdate = true; return t }, tex = picture(d, WIDE); if (see) { roll(...see); for (let i = 0; i < see[0].length; i++) if (i % 4 < 3) see[0][i] *= k }
    const w = { env: pmrem.fromEquirectangular(tex).texture, rays: r, back: back == 'see' ? see ? picture(...see) : tex : back ? hex(back) : null, blur, all: [0, 1, 2].map(i => r.reduce((s, x) => s + x.c[i] * Math.max(0, x.to.y), 0) / r.length) }; if (!later) world = w; return w
  }
  /** f.lamp({ at: [-1, 2, 1], to: thing, strength: 3, color: '#ffd9a0' or 3200 (kelvin), size: .3, angle: 40 }): a lamp nearby with soft shadows. strength is the light where it points, the world gives about 1 to 3. Without `to` it shines all around (a candle, a bulb), strength is at 1 m */
  f.lamp = ({ at = [0, 2, 0], to = null, strength = 3, color = 4500, size = .2, angle = 40, soft = .5, shadows = true } = {}) => { const c = typeof color == 'number' ? warm(color) : hex(color), l = to ? new THREE.SpotLight(c, 1, 0, rad(angle), soft, 2) : new THREE.PointLight(c, 1, 0, 2); l.castShadow = shadows; l.shadow.mapSize.set(to ? shadow : 1024, to ? shadow : 1024); l.shadow.radius = 2; const o = { at: at, to, strength, size, l }; scene.add(l); to && scene.add(l.target); lamps.push(o); return o }

  // ---- things
  const clear = [], made = m => { m.traverse(o => { if (o.isMesh) { if (o.material.userData?.clear && !clear.includes(o)) clear.push(o); o.castShadow = o.receiveShadow = !o.material.userData?.ghost; if (o.isSkinnedMesh) o.frustumCulled = false } }); return m }
  /** f.add(geometry or object, material, { at: [x, y, z], turn: [x, y, z] in degrees, scale: 2 or [1.2, 1, .9], in: parent }). With `in` it moves and turns with the parent, and `at` counts from the parent's origin, in the parent's directions and scale */
  f.add = (g, m, { at = [0, 0, 0], turn = [0, 0, 0], scale = 1, in: p = scene } = {}) => { if (m && !m.isMaterial) { ({ at = [0, 0, 0], turn = [0, 0, 0], scale = 1, in: p = scene } = m); m = null } const o = g.isBufferGeometry ? new THREE.Mesh(g, m || f.mat('plastic')) : g; if (g.attributes?.color) o.material.vertexColors = true; o.position.set(...at); o.rotation.set(...turn.map(rad)); Array.isArray(scale) ? o.scale.set(...scale) : o.scale.multiplyScalar(scale); p.add(o); return made(o) }
  /** f.sit(thing, on, sink): puts it down on the real surface of the other at its place (a house on a rock, a cup on a shelf), so that nothing floats. sink: meters into it */
  f.sit = (o, on, sink = 0) => { scene.updateMatrixWorld(true); const p = o.getWorldPosition(new V()), q = new THREE.Box3().setFromObject(o, true), hit = new THREE.Raycaster(new V(p.x, 1e4, p.z), new V(0, -1, 0)).intersectObjects([on].flat(), true)[0]; if (!hit) throw Error('sit: there is nothing of the other thing below this one'); const y = p.y + hit.point.y - q.min.y - sink; o.position.y += (y - p.y) / o.parent.getWorldScale(new V()).y; return o }
  /** An empty thing that holds others: const g = f.group({ at }); f.add(..., { in: g }) */
  f.group = o => f.add(new THREE.Group(), o || {})
  /** f.mat('ceramic', '#e9e2d4', { rough, scale, strength, second: '#color' }). The kinds stand in surface.js: plastic metal brushed ceramic glass wood stone marble concrete linen wool leather paint carpaint rubber paper gold copper chrome water wax glow ... */
  f.mat = (kind = 'plastic', color = null, o = {}) => KINDS(THREE, kind, color, o)
  Object.assign(f, shapes(f))
  /** const m = await f.model('chair.glb', { size: .9, at, turn }): size is its largest side in meters. m.play(t) or m.play(t, 'Walk') moves it, m.clips are the names */
  f.model = async (file, { size: s = 0, sit = true, ...o } = {}) => {
    const l = new GLTFLoader(); l.setMeshoptDecoder(MeshoptDecoder); const g = await l.loadAsync(file), m = new THREE.Group(); m.add(g.scene); g.scene.updateMatrixWorld(true); const b = new THREE.Box3().setFromObject(g.scene, true), c = b.getCenter(new V()), d = b.getSize(new V()); if (s) { const k = s / Math.max(d.x, d.y, d.z); g.scene.scale.multiplyScalar(k); c.multiplyScalar(k); b.min.multiplyScalar(k) } if (sit) g.scene.position.sub(new V(c.x, b.min.y, c.z))
    g.scene.traverse(x => { if (x.isMesh) for (const t of Object.values(x.material)) if (t?.isTexture) t.anisotropy = 8 }); const mixer = new THREE.AnimationMixer(g.scene); m.clips = g.animations.map(a => a.name); let was; m.play = (t, name) => { const a = name ? g.animations.find(a => a.name == name) : g.animations[0]; if (!a) throw Error(`${file} has no movement ${name || ''}. It has: ${m.clips.join(', ') || 'none'}`); if (was != a) { mixer.stopAllAction(); mixer.clipAction(a).play(); was = a } mixer.setTime(Math.max(0, t)) }; m.part = n => g.scene.getObjectByName(n) || g.scene.getObjectByName(n.replace(/[.\s]/g, x => x == '.' ? '' : '_')); return f.add(m, o)
  }
  /** await f.picture('a.jpg'): for f.mat('paper', null, { map }). A page of text or a screen: give it a <canvas> */
  f.picture = async p => { const t = p instanceof HTMLCanvasElement ? new THREE.CanvasTexture(p) : await new THREE.TextureLoader().loadAsync(p); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 16; return t }
  /** f.floor('#8a8f98', { rough: .3, kind: 'concrete', mirror: true }): flat ground at y = 0. mirror shows the things in it, sharp or soft by rough. kind 'shadow' is nothing but the shadows on it, so that a thing stands in a real place (world with back: 'see'). f.cove('#e6e1d8', { size: 3 }): a studio wall that runs softly into the floor */
  let floor, mirror
  f.floor = (color = '#77777a', { rough = .6, kind = 'plain', mirror: m = false, size: s = 60, strength, scale, at = [0, 0, 0] } = {}) => { const o = f.add(new THREE.PlaneGeometry(s, s).rotateX(-PI / 2), kind == 'shadow' ? new THREE.ShadowMaterial({ opacity: strength || .75 }) : f.mat(kind, color, { rough, mirror: m, strength, scale }), { at }); o.castShadow = false; o.userData.ground = true; floor ||= o; if (m) mirror = Object.assign(o, { rough }); return o }
  f.cove = (color = '#dcd8d0', { size: s = 3, rough = .8, kind = 'plain', behind = s * .9 } = {}) => { const p = [], r = s * .45; p.push([s * 2.4, 0], [-behind + r, 0]); for (let i = 1; i <= 24; i++) { const a = i / 24 * PI / 2; p.push([-behind + r - Math.sin(a) * r, r - Math.cos(a) * r]) } p.push([-behind, s * 3]); const g = new THREE.PlaneGeometry(s * 9, 1, 1, p.length - 1), a = g.attributes.position; for (let i = 0; i < p.length; i++) for (let j = 0; j < 2; j++) a.setXYZ(i * 2 + j, (j - .5) * s * 9, p[i][1], p[i][0]); g.computeVertexNormals(); const o = f.add(g, f.mat(kind, color, { rough })); o.material.side = THREE.DoubleSide; o.castShadow = false; o.userData.ground = true; floor ||= o; return o }
  /** Air: f.haze('#9fb2c8', .05), more is thicker. f.dust(300, { around: thing, size: .002 }): motes that drift in the light */
  f.haze = (color, thick = .05) => { scene.fog = new THREE.FogExp2(hex(color), thick) }
  const drift = []; f.dust = (n = 300, { around = [0, .5, 0], room = 1, size: s = .002, color = '#fff3dd', strength = .5 } = {}) => { const r = chance(5), m = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(s, 1), f.mat('glow', color, { strength }), n), c = v3(around), p = Array.from({ length: n }, () => [r(), r(), r(), r(), .4 + r()]), x = new THREE.Matrix4(); m.castShadow = m.receiveShadow = false; m.frustumCulled = false; scene.add(m); drift.push(t => { p.forEach((d, i) => m.setMatrixAt(i, x.makeScale(d[4], d[4], d[4]).setPosition(c.x + ((d[0] + t * .006 * (d[3] - .3)) % 1 - .5) * 2 * room + noise(t * .3 + d[3] * 50, i) * .02 * room, c.y + ((d[1] + t * .004) % 1 - .5) * 1.4 * room, c.z + (d[2] - .5) * 2 * room + noise(t * .25 + d[3] * 90, i + 999) * .02 * room))); m.instanceMatrix.needsUpdate = true }); return m }

  // ---- camera and look
  /** The light of the finished picture. exposure in stops, warm -1 to 1, contrast 0 to 1, grain, bloom, vignette, fringe, shadows and lights tint with [r, g, b] around 0 */
  f.grade = ({ exposure, warm: w, contrast, sat, grain, bloom, vignette, fringe, shadows: s, lights: l } = {}) => { const u = last.uniforms; if (exposure != null) u.toneMappingExposure.value = 1.1 * 2 ** exposure; if (w != null) u.gain.value.set(1 + .18 * w, 1, 1 - .22 * w); for (const [k, v] of Object.entries({ contrast, sat, grain, bloom, vign: vignette, fringe })) if (v != null) u[k].value = v; if (s) u.shadows.value.set(...s); if (l) u.lights.value.set(...l) }
  const ball = new WeakMap(), measure = o => { if (!ball.has(o)) { o.updateWorldMatrix(true, true); const b = new THREE.Box3().setFromObject(o, true).getBoundingSphere(new THREE.Sphere()); ball.set(o, { c: o.worldToLocal(b.center.clone()), r: b.radius }) } const { c, r } = ball.get(o); o.updateWorldMatrix(true, false); return new THREE.Sphere(o.localToWorld(c.clone()), r) }
  const round = on => { const l = [on].flat().filter(x => x?.isObject3D); if (!l.length) return new THREE.Sphere(v3(on), .5); const s = measure(l[0]); l.slice(1).forEach(o => s.union(measure(o))); return s }
  const last_ = { stop: 0, focus: 1, lens: 50 }
  /** { on: thing or [things] or [x, y, z], around: 20, above: 10, lens: 50, fill: .6 (how much of the picture it takes), stop: 2.8 (0 is sharp everywhere), focus: thing or point or meters, shift: [.17, 0] (moves it in the picture, a sixth to the right), roll, shake: .3 (held by hand), dist: meters instead of fill }, or { at, look } by hand */
  function look(c, t) {
    const s = round(c.on ?? c.look ?? [0, 0, 0]), L = c.lens || 50, half = Math.atan(18 / L), wide = W >= H, v = wide ? 2 * Math.atan(Math.tan(half) * H / W) : 2 * half, small = Math.min(v / 2, Math.atan(Math.tan(v / 2) * W / H)), to = c.look ? v3(c.look) : s.center.clone(), d = c.dist || s.radius / Math.sin(small) / (c.fill || .6) * .82; cam.fov = v * 180 / PI; cam.aspect = W / H
    const at = c.at ? v3(c.at) : to.clone().add(way(c.around ?? 20, c.above ?? 10).multiplyScalar(d)), k = (c.shake || 0) * .012; if (k) { to.add(new V(noise(t * .9, 1) + .3 * noise(t * 3.1, 4), noise(t * .8, 2) + .3 * noise(t * 2.7, 5), 0).multiplyScalar(k * at.distanceTo(to))); at.add(new V(noise(t * .5, 7), noise(t * .6, 8), noise(t * .4, 9)).multiplyScalar(k * .6 * at.distanceTo(to))) }
    cam.position.copy(at); cam.up.set(0, 1, 0); cam.lookAt(to); cam.rotateZ(rad(c.roll || 0)); const far = at.distanceTo(to); cam.near = Math.max(.002, far * .02); cam.far = Math.max(200, far * 60); cam.updateProjectionMatrix(); if (c.shift) { cam.projectionMatrix.elements[8] -= 2 * c.shift[0]; cam.projectionMatrix.elements[9] -= 2 * c.shift[1] } cam.updateMatrixWorld(true)
    last_.lens = L; last_.stop = c.stop || 0; last_.focus = typeof c.focus == 'number' ? c.focus : c.focus ? round(c.focus).center.sub(at).dot(cam.getWorldDirection(new V())) : Math.max(cam.near * 2, far - (c.on?.isObject3D || Array.isArray(c.on) && c.on[0]?.isObject3D ? s.radius * .5 : 0))
  }
  const shots = []; let all = { camera: null, draw: null }, now = null, hide = new Set()
  /** One shot for all: f.camera(t => ({ ... })) and f.draw(t => { ... }). Or several: f.shot(3, { show: [things only in this one], camera: t => ({...}), draw: t => {...}, world, grade }). t begins at 0 in each. draw() gets t alone and sets everything from it: never add up from picture to picture */
  f.camera = c => { all.camera = typeof c == 'function' ? c : () => c }; f.draw = d => { all.draw = d }; f.shot = (s, o) => { shots.push({ seconds: s, from: shots.reduce((a, x) => a + x.seconds, 0), ...o }); (o.show || []).forEach(x => hide.add(x)); f.seconds = shots.reduce((a, x) => a + x.seconds, 0) }
  /** f.pin(element, thing or point): an HTML element stays at that place of the picture */
  const pins = []; f.pin = (e, p) => { Object.assign(e.style, { position: 'fixed', left: 0, top: 0 }); pins.push([e, p]) }
  /** Comes out of black and goes into it, words of HTML too: f.fade(.5, 1) in seconds */
  let fades = [0, 0]; f.fade = (a = .5, b = .8) => { fades = [a, b] }
  /** For the sound, in seconds of the film: f.cue('thud', 1.2, { size: .3 }). `cut` makes it */
  f.cues = []; f.cue = (what, at, o = {}) => f.cues.push({ do: what, at, ...o })

  let area; const span = () => { const b = new THREE.Box3(); let any; scene.updateMatrixWorld(true); scene.traverseVisible(o => { if (o.isMesh && (o.castShadow || clear.includes(o)) && !o.userData.ground) { b.expandByObject(o, o.isSkinnedMesh); any = true } }); return any ? b.getBoundingSphere(new THREE.Sphere()) : new THREE.Sphere(new V(), 1) }
  const move = (s, t) => { f.t = t; surface.value = t; s.draw?.(t); drift.forEach(d => d(t)) }, surface = SURFACE.time
  function enter(s) { now = s; hide.forEach(o => { o.visible = !!(s.show || []).includes(o) }); if (s.grade) f.grade(s.grade); const w = s.world || world; scene.environment = w.env; scene.background = w.back; scene.backgroundBlurriness = w.blur; s.light = w; area = null; for (const k of [0, .5, 1]) { move(s, s.seconds * k); const b = span(); area = area ? area.union(b) : b } const g = floor ? floor.material.color : hex('#555'); bounce.color.setRGB(0, 0, 0); bounce.groundColor.setRGB(w.all[0] * g.r * .3, w.all[1] * g.g * .3, w.all[2] * g.b * .3); bounce.intensity = 1 }
  const order = [shuffled(N, 11), shuffled(N, 12), shuffled(N, 13)], M = new THREE.Matrix4(), bias = new THREE.Matrix4().set(.5, 0, 0, .5, 0, .5, 0, .5, 0, 0, .5, .5, 0, 0, 0, 1)
  function expose(s, t, i) {
    clear.forEach(o => { o.castShadow = (i * .618034) % 1 < o.material.userData.clear }); move(s, t); const c = (s.camera || all.camera || (() => ({ on: [0, .5, 0] })))(t); look(c, t)
    const P = cam.projectionMatrix.elements, [jx, jy] = R2(i), tent = x => x < .5 ? Math.sqrt(2 * x) - 1 : 1 - Math.sqrt(2 - 2 * x); P[8] += tent(jx) * 1.5 / W; P[9] += tent(jy) * 1.5 / H
    if (last_.stop) { const a = last_.lens / 2000 / last_.stop, [x, y] = disc(R2(order[0][i])); cam.translateX(x * a); cam.translateY(y * a); P[8] -= x * a / last_.focus * P[0]; P[9] -= y * a / last_.focus * P[5]; cam.updateMatrixWorld(true) }
    cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert()
    sun.forEach((l, k) => { const r = s.light.rays[order[1][i] * KEYS + k], R = area.radius * 1.1, z = l.shadow.camera; l.color.setRGB(...r.c); l.intensity = 1 / KEYS; l.target.position.copy(area.center); l.position.copy(area.center).addScaledVector(r.to, R * 3); l.target.updateMatrixWorld(); l.updateMatrixWorld(); z.left = z.bottom = -R; z.right = z.top = R; z.near = R * .5; z.far = R * 6; z.updateProjectionMatrix(); l.shadow.normalBias = R * 2 / shadow * 1.6; l.shadow.bias = -.0004 })
    for (const o of lamps) { const p = v3(o.at), q = o.to ? v3(o.to) : null, [x, y] = disc(R2(order[2][i])), d = q ? q.clone().sub(p) : new V(0, -1, 0), far = d.length(), a = new V(0, 1, .001).cross(d).normalize(), b = d.clone().cross(a).normalize(); p.addScaledVector(a, x * o.size / 2).addScaledVector(b, y * o.size / 2); o.l.position.copy(p); o.l.intensity = o.strength * (q ? far * far : 1); if (q) { o.l.target.position.copy(q); o.l.target.updateMatrixWorld() } o.l.shadow.camera.near = Math.max(.01, far * .03); o.l.shadow.camera.far = Math.max(far * 6, 10); o.l.shadow.normalBias = far * .0008; o.l.shadow.bias = -o.l.shadow.camera.near * .0006 / far }        // less than a thousandth of the way, at the thing
    if (mirror?.visible) { const m = mirror.material.userData.mirror, [x, y] = disc(R2(order[2][(i * 7) % N])), g = mirror.rough ** 2 * .9, n = new V(x * g, 1, y * g).normalize(), h = mirror.getWorldPosition(new V()); M.set(1 - 2 * n.x * n.x, -2 * n.x * n.y, -2 * n.x * n.z, 0, -2 * n.x * n.y, 1 - 2 * n.y * n.y, -2 * n.y * n.z, 0, -2 * n.x * n.z, -2 * n.y * n.z, 1 - 2 * n.z * n.z, 0, 0, 0, 0, 1); const e = cam.position.clone().sub(h).applyMatrix4(M).add(h), dir = cam.getWorldDirection(new V()).applyMatrix4(M); two.up.set(0, 1, 0).applyQuaternion(cam.quaternion).applyMatrix4(M); two.position.copy(e); two.lookAt(e.clone().add(dir)); two.updateMatrixWorld(true); two.projectionMatrix.copy(cam.projectionMatrix); two.projectionMatrix.elements[8] *= -1
      // nothing that is still below the ground may show in it: the near side of the picture is laid onto the plane (Lengyel)
      const Q = two.projectionMatrix.elements, c = new THREE.Plane(new V(0, 1, 0), -h.y - 2e-5).applyMatrix4(two.matrixWorldInverse), L = new THREE.Vector4(c.normal.x, c.normal.y, c.normal.z, c.constant); L.multiplyScalar(2 / L.dot(new THREE.Vector4((Math.sign(L.x) + Q[8]) / Q[0], (Math.sign(L.y) + Q[9]) / Q[5], -1, (1 + Q[10]) / Q[14]))); mirror.material.userData.matrix.value.copy(bias).multiply(two.projectionMatrix).multiply(two.matrixWorldInverse); Q[2] = L.x; Q[6] = L.y; Q[10] = L.z + 1; Q[14] = L.w
      m.value ||= buf(W >> 1, H >> 1, THREE.HalfFloatType, { depthBuffer: true }); mirror.visible = false; gl.setRenderTarget(m.value); gl.setClearColor(0, 1); gl.clear(); gl.render(scene, two); mirror.visible = true; mirror.material.userData.map.value = m.value.texture }
    gl.setRenderTarget(one); gl.setClearColor(0, 1); gl.clear(); gl.render(scene, cam); draw(add, sum)
  }
  f.about = () => ({ seconds: f.seconds, fps, size, cues: f.cues })
  f.ready = new Promise(r => { f.go = r })
  let drawn = async (t, n) => {
    if (!shots.length) shots.push({ seconds: f.seconds, from: 0, draw: all.draw, whole: true }); const s = shots.findLast(s => t >= s.from - 1e-6) || shots[0], at = t - s.from; if (s != now) enter(s)
    gl.setRenderTarget(sum); gl.setClearColor(0, 0); gl.clear(); for (let i = 0; i < N; i++) expose(s, clamp(at + ((i + .5) / N - .5) * shutter / fps, 0, s.seconds), i)
    let a = sum.texture; const u = last.uniforms; steps.forEach((b, i) => { down.uniforms.a.value = a; down.uniforms.px.value.set(1 / (i ? steps[i - 1].width : W), 1 / (i ? steps[i - 1].height : H)); draw(down, b); a = b.texture }); for (let i = steps.length - 1; i; i--) { up.uniforms.a.value = steps[i].texture; up.uniforms.px.value.set(1 / steps[i].width, 1 / steps[i].height); draw(up, steps[i - 1]) }
    if (q.get('whole')) u.grain.value = 0;        // cut lays one grain over all shots of a film
    u.seed.value = Math.round(t * fps) % 997; u.fade.value = clamp(fades[0] ? t / fades[0] : 1) * clamp(fades[1] ? (f.seconds - t - 1 / fps) / fades[1] : 1); draw(last, null)
    look((s.camera || all.camera || (() => ({ on: [0, .5, 0] })))(at), at); for (const [e, p] of pins) { const v = (p?.isObject3D ? round(p).center : v3(typeof p == 'function' ? p(at) : p)).project(cam); e.style.transform = `translate(${(v.x * .5 + .5) * W}px, ${(.5 - v.y * .5) * H}px)`; e.style.visibility = v.z > 1 ? 'hidden' : '' }
  }
  f.render = drawn; world = null; await f.world('studio', rest.world || {}); window.reel = { ready: f.ready, about: f.about, draw: (t, n) => drawn(t, n) }; f.go(); return f
}

// ---- shapes, in meters, with soft edges as real things have them
const lumps = (x, y, z, seed = 1) => { const f = Math.floor, s = WAYS.smooth, h = (a, b, d) => hash(a * 1.7 + b * 57.3 + d * 113.1 + seed), [i, j, k, a, b, d] = [f(x), f(y), f(z), s(x - f(x)), s(y - f(y)), s(z - f(z))]; return mix(mix(mix(h(i, j, k), h(i + 1, j, k), a), mix(h(i, j + 1, k), h(i + 1, j + 1, k), a), b), mix(mix(h(i, j, k + 1), h(i + 1, j, k + 1), a), mix(h(i, j + 1, k + 1), h(i + 1, j + 1, k + 1), a), b), d) }
function shapes(f) {
  const bent = (p, n = 12) => new THREE.CatmullRomCurve3(p.map(a => new V(...a)), false, 'centripetal').getPoints(p.length * n)
  return {
    /** f.box(w, h, d, edge): stands on y = 0, like all of these. For f.many with thousands: f.box(w, h, d, edge, 1), a tenth of the work */
    box: (w = .1, h = .1, d = .1, edge = Math.min(w, h, d) * .06, fine = 4) => new RoundedBoxGeometry(w, h, d, fine, edge).translate(0, h / 2, 0),
    /** f.ball(r): this one alone has its middle at its origin, so that it can roll: at: [0, r, 0] */
    ball: (r = .05) => new THREE.SphereGeometry(r, 96, 64),
    /** What grows, is baked or is soft (bread, fruit, cushion, hill): f.formed(.1, (p, n) => { p.y *= .7; p.multiplyScalar(1 + .05 * n(p, 30)); return '#b5763a' }). .1 is the radius of the ball it starts from, or give it a geometry. Change each point p as you like. What you give back is its color there (optional; then give it a white f.mat of its own). n(p, 30) is soft chance, -1 to 1, in lumps of 1/30 m. Its middle is at its origin, f.sit puts it down */
    formed: (g = .05, fn) => { if (!g.isBufferGeometry) { g = new THREE.IcosahedronGeometry(g, 90); g.deleteAttribute('uv'); g.deleteAttribute('normal'); g = mergeVertices(g, 1e-6) } else g = g.clone(); const p = g.attributes.position, v = new V(), c = new THREE.Color(), col = new Float32Array(p.count * 3).fill(1), n = (q, often = 1) => lumps(q.x * often, q.y * often, q.z * often) * 2 - 1; let any = false; for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); const k = fn(v, n); if (k != null) { any = true; c.set(k).toArray(col, i * 3) } p.setXYZ(i, v.x, v.y, v.z) } if (any) g.setAttribute('color', new THREE.BufferAttribute(col, 3)); g.computeVertexNormals(); return g },
    /** f.rock(size, seed, { flat: .8 }): stone, cliff, island, lump of coal. Each seed is another one. Its middle is at its origin: sink it in by a third */
    rock: (size = 1, seed = 1, { flat = .8, cuts = 40 } = {}) => { const r = size / 2, g = new THREE.IcosahedronGeometry(1, 40), p = g.attributes.position, v = new V(), c = chance(seed * 97), l = Array.from({ length: cuts }, () => [new V(c() - .5, (c() - .5) * .9, c() - .5).normalize(), .58 + c() * .36]), w = (x, y, z) => lumps(x, y, z, seed)
      for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); for (const [n, d] of l) { const o = v.dot(n) - d; if (o > 0) v.addScaledVector(n, -o * .9) } let b = 0; for (let q = 3, a = .09; q < 60; q *= 2.1, a *= .5) b += a * (w(v.x * q, v.y * q * 1.6, v.z * q) - .5); v.multiplyScalar(1 + b); p.setXYZ(i, v.x * r, v.y * r * flat, v.z * r) } g.deleteAttribute('uv'); g.deleteAttribute('normal'); const k = mergeVertices(g, r * 1e-4); k.computeVertexNormals(); return k },
    /** f.can(r, h, edge): a cylinder */
    can: (r = .04, h = .1, edge = Math.min(r, h) * .06) => { const p = [[0, 0]], e = edge, a = [...Array(7).keys()].map(i => i / 6 * PI / 2); a.forEach(x => p.push([r - e + Math.sin(x) * e, e - Math.cos(x) * e])); a.forEach(x => p.push([r - e + Math.cos(x) * e, h - e + Math.sin(x) * e])); p.push([0, h]); return toCreasedNormals(new THREE.LatheGeometry(p.map(q => new THREE.Vector2(...q)), 128), .9) },
    /** f.turned([[r, y], ...], { soft: true }): cup, bottle, lamp, wheel from half an outline, from the axis below around to the axis above. A third value 1 keeps that corner sharp */
    turned: (p, { soft = true, around = 160 } = {}) => { const out = []; let part = []; const end = () => { if (part.length > 2 && soft) out.push(...new THREE.CatmullRomCurve3(part.map(q => new V(q[0], q[1], 0)), false, 'centripetal').getPoints(part.length * 10)); else out.push(...part.map(q => new V(q[0], q[1], 0))) }; p.forEach((q, i) => { part.push(q); if (q[2] && i) { end(); part = [q] } }); end(); return toCreasedNormals(new THREE.LatheGeometry(out.filter((q, i) => !i || q.distanceToSquared(out[i - 1]) > 1e-12).map(q => new THREE.Vector2(Math.max(0, q.x), q.y)), around), .7) },
    /** f.tube([[x, y, z], ...], r): wire, handle, hose */
    tube: (p, r = .004, closed = false) => new THREE.TubeGeometry(new THREE.CatmullRomCurve3(p.map(a => new V(...a)), closed, 'centripetal'), p.length * 24, r, 20, closed),
    /** f.cutout([[x, y], ...] or a THREE.Shape, thick, edge): a flat form with thickness, standing, its front to +z */
    cutout: (p, thick = .01, edge = thick * .15) => { const s = p.getPoints ? p : new THREE.Shape(p.map(q => new THREE.Vector2(...q))); return toCreasedNormals(new THREE.ExtrudeGeometry(s, { depth: thick - 2 * edge, bevelSize: edge, bevelOffset: -edge, bevelThickness: edge, bevelSegments: 4, curveSegments: 32 }).translate(0, 0, -thick / 2 + edge), .6) },
    /** await f.svg('logo.svg', { size: .3, thick: .02 }): each form of it a thing of its own in a group, in its color */
    svg: async (file, { size = .3, thick = .02, edge = thick * .12, mat = c => f.mat('plastic', c) } = {}) => { const d = await new SVGLoader().loadAsync(file), g = new THREE.Group(); d.paths.forEach((p, i) => SVGLoader.createShapes(p).forEach(s => { const m = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: 1, bevelEnabled: false, curveSegments: 24 }), mat('#' + p.color.getHexString(), i)); g.add(m) })); const b = new THREE.Box3().setFromObject(g), c = b.getCenter(new V()), k = size / Math.max(b.max.x - b.min.x, b.max.y - b.min.y); g.children.forEach(m => m.geometry.translate(-c.x, -c.y, -.5).scale(k, -k, -thick)); g.children.forEach(m => { m.geometry = toCreasedNormals(m.geometry, .6) }); return f.add(g, {}) },
    /** await f.letters('ASTRID', { high: .2, thick: .05, font: 'Schibsted Grotesk', weight: 700, mat }): a group with one thing for each letter, standing on y = 0, the middle at x = 0 */
    letters: async (text, { high = .2, thick = high * .2, edge = high * .012, font = 'Schibsted Grotesk', weight = 700, mat = f.mat('plastic'), ...o } = {}) => { const j = await (await fetch('/glyphs?' + new URLSearchParams({ text, font, weight }))).json(), k = high / j.cap, g = new THREE.Group(); for (const l of j.letters) { const s = new THREE.ShapePath(); let c = []; for (const [type, x, y] of l.path) { if (type == 0) s.moveTo(x, y); else if (type == 1) s.lineTo(x, y); else { c.push(x, y); if (c.length == 6) { s.bezierCurveTo(...c); c = [] } } } const sh = s.toShapes(); if (!sh.length) continue; const e = new THREE.ExtrudeGeometry(sh, { depth: (thick - 2 * edge) / k, bevelSize: edge / k, bevelOffset: -edge / k * .6, bevelThickness: edge / k, bevelSegments: 4, curveSegments: 16 }); e.computeBoundingBox(); const mid = (e.boundingBox.min.x + e.boundingBox.max.x) / 2; e.translate(-mid, 0, -(thick - 2 * edge) / k / 2).scale(k, k, k); const m = new THREE.Mesh(toCreasedNormals(e, .6), mat); m.position.x = (l.x + mid - j.width / 2) * k; m.name = l.c; g.add(m) } return f.add(g, o) },
    /** f.many(geometry, material, 500, (i, r) => ({ at, turn, scale })): r() is chance. Move them with m.set(fn) in draw */
    many: (g, m, n, how) => { const o = new THREE.InstancedMesh(g, m, n), d = new THREE.Object3D(); o.set = h => { const r = chance(3); for (let i = 0; i < n; i++) { const { at = [0, 0, 0], turn = [0, 0, 0], scale = 1 } = h(i, r); d.position.set(...at); d.rotation.set(...turn.map(rad)); Array.isArray(scale) ? d.scale.set(...scale) : d.scale.setScalar(scale); d.updateMatrix(); o.setMatrixAt(i, d.matrix) } o.instanceMatrix.needsUpdate = true; o.computeBoundingSphere() }; o.set(how); return f.add(o, {}) }, bent
  }
}
