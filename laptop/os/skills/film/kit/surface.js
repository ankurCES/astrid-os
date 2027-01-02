// What things are made of. Each surface is worked out for the point of the thing itself, in meters, so it fits every form without a picture wrapped around it. Colors are the ones of the dry thing in white light
const time = { value: 0 }; export const SURFACE = { time }
const GLSL = /* glsl */`
uniform vec3 sB; uniform vec4 sA; uniform float sT; float sF; varying vec3 vS; varying vec3 vN0;
float h3( vec3 p ) { p = fract( p * vec3( .1031, .1030, .0973 ) ); p += dot( p, p.yxz + 33.33 ); return fract( ( p.x + p.y ) * p.z ); }
float vn( vec3 p ) { vec3 i = floor( p ), f = fract( p ); f = f * f * ( 3. - 2. * f ); return mix( mix( mix( h3( i ), h3( i + vec3( 1, 0, 0 ) ), f.x ), mix( h3( i + vec3( 0, 1, 0 ) ), h3( i + vec3( 1, 1, 0 ) ), f.x ), f.y ), mix( mix( h3( i + vec3( 0, 0, 1 ) ), h3( i + vec3( 1, 0, 1 ) ), f.x ), mix( h3( i + vec3( 0, 1, 1 ) ), h3( i + vec3( 1, 1, 1 ) ), f.x ), f.y ), f.z ); }
float fbm( vec3 p ) { float s = 0., a = .5; for ( int i = 0; i < 5; i ++ ) { s += a * vn( p ); p = p * 2.03 + 17.1; a *= .5; } return s; }
vec2 cell( vec3 p ) { vec3 i = floor( p ), f = fract( p ); vec2 d = vec2( 9. ); for ( int z = -1; z < 2; z ++ ) for ( int y = -1; y < 2; y ++ ) for ( int x = -1; x < 2; x ++ ) { vec3 g = vec3( x, y, z ), r = g + vec3( h3( i + g ), h3( i + g + 31.7 ), h3( i + g + 77.3 ) ) - f; float q = dot( r, r ); if ( q < d.x ) d = vec2( q, d.x ); else if ( q < d.y ) d.y = q; } return sqrt( d ); }
vec2 face( vec3 p ) { vec3 n = abs( vN0 ); return n.y > n.x && n.y > n.z ? p.xz : n.x > n.z ? p.zy : p.xy; }
float soft( float d ) { return 1. - smoothstep( .25, 1., length( fwidth( vS ) ) / d ); }
// p in meters over the size of the pattern. Gives back the height in meters
float surface( inout vec3 c, inout float r, inout float m ) {
	vec3 p = vS / sA.x; float k = sA.y, h = 0.;
	#if KIND == 1       // used: fingers, wiping, fine scratches
		float s = fbm( p * 22. ), f = smoothstep( .48, .72, fbm( p * 9. + 5. ) ); r += k * ( ( s - .5 ) * .14 + f * .09 ); h = k * 2.5e-6 * vn( p * 900. );
	#elif KIND == 2     // brushed along x, or round the axis of what was turned
		vec3 q = sA.z > .5 ? vec3( atan( p.z, p.x ) * .2, p.y * 2600., length( p.xz ) * 2600. ) : vec3( p.x * 14., p.y * 2600., p.z * 2600. ); float s = vn( q ) * .6 + vn( q * vec3( 2., 2.7, 2.7 ) ) * .4; r += k * ( s - .5 ) * .22; c *= 1. - k * .1 * s; h = k * 9e-6 * s * soft( 1.2e-3 ); r += .08 * k * ( 1. - soft( 1.2e-3 ) );
	#elif KIND == 3     // wood, grown along x
		vec3 w = p * vec3( 1.1, 5., 5. ), q = vec3( 0., p.yz ) + .05 * vec3( 0., fbm( w ) - .5, fbm( w + 9. ) - .5 ); float d = length( q.yz * vec2( 1., .45 ) + vec2( .13, .05 ) ) * 70. + .8 * fbm( p * vec3( 5., 40., 40. ) ), g = fract( d ), id = h3( vec3( floor( d ), 3., 7. ) ), ring = smoothstep( 0., .8, g ) * ( 1. - smoothstep( .88, 1., g ) ) * ( .25 + .75 * id ); float fiber = vn( p * vec3( 16., 900., 900. ) ) * .5 + vn( p * vec3( 50., 3200., 3200. ) ) * .5, pore = smoothstep( .66, .92, vn( p * vec3( 38., 1700., 1700. ) ) ) * soft( 1.5e-3 );
		c = mix( c, sB, clamp( k * ( ring * .5 + ( fbm( p * vec3( 1.2, 9., 9. ) ) - .5 ) * .7 ), 0., 1. ) ) * ( .84 + .24 * fiber ) * ( 1. - .4 * pore * k ); r += .14 * ( fiber - .5 ) + .1 * pore; h = k * ( 7e-6 * fiber - 3e-5 * pore );
	#elif KIND == 4     // stone, concrete, plaster
		float a = fbm( p * 7. ), b = fbm( p * 60. + 3. ), pit = smoothstep( .3, .08, cell( p * 130. ).x ) * step( .62, vn( p * 31. ) ); c *= .72 + .42 * a + .22 * ( b - .5 ); c = mix( c, sB, .35 * smoothstep( .45, .75, fbm( p * 3. + 8. ) ) ); c *= 1. - .5 * pit; r += ( b - .5 ) * .25; h = k * ( 2.4e-4 * b + 4e-5 * vn( p * 900. ) - 5e-4 * pit );
	#elif KIND == 5     // marble
		vec3 q = p * 5. + 1.6 * vec3( fbm( p * 6. ), fbm( p * 6. + 7. ), fbm( p * 6. + 3. ) ); float v = pow( 1. - abs( 2. * fbm( q ) - 1. ), 9. ), w = pow( 1. - abs( 2. * fbm( q * 2.7 + 4. ) - 1. ), 14. ); c = mix( c * ( .93 + .1 * fbm( p * 3. ) ), sB, clamp( k * ( v * .75 + w * .4 ), 0., 1. ) ); r += .03 * fbm( p * 40. );
	#elif KIND == 6     // woven: linen, cotton, canvas. One thread is .5 mm
		vec2 u = face( p ) / 5e-4 + .35 * vec2( vn( p * 300. ), vn( p * 300. + 9. ) ), i = floor( u ), f = fract( u ) - .5; float over = mod( i.x + i.y, 2. ), t = over > .5 ? f.x : f.y, l = over > .5 ? f.y : f.x, up = sqrt( max( 0., 1. - 3.6 * t * t ) ) * ( 1. - 1.1 * l * l ), a = soft( 6e-4 ), y = h3( vec3( over > .5 ? i.x : i.y, over, 3. ) ); c *= mix( 1., ( .55 + .5 * up ) * ( .86 + .28 * y ), a * k ) * ( .92 + .16 * fbm( p * 25. ) ); h = k * a * 1.3e-4 * up + 3e-4 * k * fbm( p * 30. );
	#elif KIND == 7     // leather
		vec2 q = cell( p * 620. + 1.5 * vn( p * 200. ) ), q2 = cell( p * 250. ); float a = smoothstep( .02, .3, q.y - q.x ), b = smoothstep( .0, .2, q2.y - q2.x ), g = soft( 1.6e-3 ); c *= mix( .9, .68 + .32 * a * ( .6 + .4 * b ), g ) * ( .84 + .3 * fbm( p * 18. ) ); r += .1 * ( 1. - a ) * g - .05; h = k * g * ( 7e-5 * a + 6e-5 * b ) + k * 2.2e-4 * fbm( p * 45. );
	#elif KIND == 8     // felt, wool, carpet
		float a = fbm( p * vec3( 900. ) ), b = vn( p * vec3( 2600., 500., 2600. ) ); c *= .62 + .5 * a + .25 * b * soft( 1e-3 ); h = k * ( 3e-4 * a + 1e-4 * b );
	#elif KIND == 9     // glazed clay with specks
		vec2 q = cell( p * 210. ); float s = smoothstep( .24, .14, q.x ) * step( .66, vn( p * 190. ) ); c = mix( c * ( .94 + .1 * fbm( p * 16. ) ), sB, s * .8 * k ); r += .05 * ( fbm( p * 30. ) - .5 ); h = k * 1.6e-4 * fbm( p * 42. );
	#elif KIND == 10    // paint from a gun, with a little orange peel
		float a = vn( p * 420. ) * .6 + vn( p * 800. ) * .4; h = k * 5e-6 * a; r += .04 * ( fbm( p * 12. ) - .5 );
	#elif KIND == 11    // worn: paint that came off at places, rust or metal under it
		float a = fbm( p * 11. ) * .75 + fbm( p * 70. ) * .3, e = smoothstep( .56, .6, a + .1 * ( k - 1. ) ); c = mix( c * ( .88 + .2 * fbm( p * 30. ) ), sB * ( .55 + .8 * fbm( p * 160. ) ), e ); r = mix( r, .78, e ); m = mix( m, .25, e ); h = -1.4e-4 * e + 6e-5 * e * fbm( p * 500. );
	#elif KIND == 12    // ground: earth, sand, asphalt
		float a = fbm( p * 1.3 ), b = fbm( p * 21. ), g = vn( p * 420. ); c = mix( c, sB, smoothstep( .35, .7, a ) ) * ( .62 + .5 * b + .25 * g ); h = k * ( 6e-3 * b + 9e-4 * g ); r += .1 * ( g - .5 );
	#elif KIND == 13    // water. sA.w is how fast
		float t = sT * sA.w; vec2 w = vS.xz / sA.x; float a = 0., b = 1., f = 9.; for ( int i = 0; i < 6; i ++ ) { float j = float( i ), q = j * 2.4; vec2 d = vec2( cos( q ), sin( q ) ); a += b * ( sin( dot( d, w ) * f + t * sqrt( f ) * 2.2 + 3. * vn( vec3( w * f * .2, j + t * .3 ) ) ) ); b *= .58; f *= 1.75; } h = k * 1.5e-3 * a * sA.x;
	#elif KIND == 14    // paper, card
		float a = vn( p * vec3( 1400. ) ), b = fbm( p * 260. ); c *= .96 + .05 * b; h = k * ( 9e-6 * a + 2.6e-5 * b );
	#endif
	return h;
}
vec3 bumped( vec3 n, float h ) { vec3 P = - vViewPosition, x = dFdx( P ), y = dFdy( P ), a = cross( y, n ), b = cross( n, x ); float d = dot( x, a ); vec3 g = sign( d ) * ( dFdx( h ) * a + dFdy( h ) * b ); return normalize( abs( d ) * n - g ); }
`
//            number  color      second     roughness, and the rest as MeshPhysicalMaterial knows it
const K = {
  plain: [0, '#9a9a9a', '#000', { roughness: .6 }], plastic: [1, '#d8432f', '#000', { roughness: .36 }], satin: [1, '#23262b', '#000', { roughness: .5, strength: .6 }], rubber: [14, '#1b1c1e', '#000', { roughness: .82, strength: 2 }],
  metal: [1, '#c4c6c9', '#000', { roughness: .24, metalness: 1 }], chrome: [1, '#e2e4e6', '#000', { roughness: .05, metalness: 1, strength: .35 }], gold: [1, '#f0bf63', '#000', { roughness: .2, metalness: 1 }], copper: [1, '#dd8a68', '#000', { roughness: .26, metalness: 1 }], brass: [1, '#d9b56a', '#000', { roughness: .28, metalness: 1 }],
  brushed: [2, '#b9bcc0', '#000', { roughness: .32, metalness: 1 }], anodized: [10, '#3c5a7d', '#000', { roughness: .36, metalness: 1, strength: 3 }], cast: [4, '#4a4c50', '#5a5148', { roughness: .62, metalness: .85, strength: .35, scale: .3 }],
  ceramic: [9, '#e7dfd0', '#5b4636', { roughness: .5, clearcoat: 1, clearcoatRoughness: .07 }], porcelain: [10, '#f1efe9', '#000', { roughness: .4, clearcoat: 1, clearcoatRoughness: .04, strength: 2 }],
  wood: [3, '#b07a48', '#6b3f20', { roughness: .52 }], oak: [3, '#c49a66', '#8d6236', { roughness: .56 }], walnut: [3, '#6d4630', '#36201a', { roughness: .46 }], varnished: [3, '#a5683a', '#5a2f17', { roughness: .45, clearcoat: .9, clearcoatRoughness: .08 }],
  stone: [4, '#8c877f', '#6d675f', { roughness: .8 }], concrete: [4, '#9b9a96', '#7f7d78', { roughness: .84, strength: .8 }], plaster: [4, '#e3ddd2', '#d2cabb', { roughness: .9, strength: .5, scale: 2 }], marble: [5, '#ece9e4', '#7c7d84', { roughness: .24 }], dark_marble: [5, '#17181b', '#b59a6a', { roughness: .2, strength: .7 }],
  linen: [6, '#cfc4ae', '#000', { roughness: .92, sheen: .3 }], canvas: [6, '#7f8a6b', '#000', { roughness: .94, scale: 1.7 }], wool: [8, '#a33b34', '#000', { roughness: 1, sheen: .8 }], velvet: [8, '#3b1f4f', '#000', { roughness: 1, sheen: 1, strength: .4 }], leather: [7, '#6a3d22', '#000', { roughness: .5 }],
  paint: [10, '#2f6fd8', '#000', { roughness: .45, clearcoat: .5, clearcoatRoughness: .2 }], carpaint: [10, '#8f1620', '#000', { roughness: .38, metalness: .55, clearcoat: 1, clearcoatRoughness: .03 }], worn: [11, '#35675f', '#8a5a3a', { roughness: .5 }],
  paper: [14, '#f2eee6', '#000', { roughness: .92 }], earth: [12, '#5b4a39', '#7c6a50', { roughness: .95 }], sand: [12, '#cdb58c', '#b89c70', { roughness: .96, strength: .6 }], asphalt: [12, '#2c2d2f', '#3a3a3b', { roughness: .85, strength: .5, scale: .5 }], water: [13, '#0d2a33', '#000', { roughness: .03, speed: 1 }],
  // the color of a liquid is what light keeps after 5 cm in it. Water has none
  // glass is a wall: cup, bottle, window, bulb. It is nothing but what shines in it, so one sees what is inside. crystal is full: ball, lens, block, and bends what is behind it
  glass: [15, '#ffffff', '#000', { roughness: 0, metalness: 1, clear: .16 }], crystal: [0, '#ffffff', '#000', { roughness: 0, transmission: 1, ior: 1.5, thickness: .06, clear: .35 }], frosted: [1, '#ffffff', '#000', { roughness: .42, transmission: 1, ior: 1.5, thickness: .004, clear: .5 }], liquid: [0, '#ffffff', '#000', { roughness: 0, transmission: 1, ior: 1.34, thickness: .05, clear: .4 }], wax: [10, '#f0dfc0', '#000', { roughness: .5, clearcoat: .25, clearcoatRoughness: .35, strength: 4 }], skin: [7, '#d9a083', '#000', { roughness: .5, scale: .4, strength: .35, sheen: .25 }]
}
/** rough, second (its other color), scale (how big the pattern is, 1 is real), strength (of the pattern), around: true (brushed on a lathe), map (a picture), and everything of MeshPhysicalMaterial */
export function KINDS(THREE, kind, color, { rough, second, scale, strength, around = false, mirror = false, map = null, ...more } = {}) {
  if (kind == 'glow') { const m = new THREE.MeshBasicMaterial({ color: new THREE.Color(color || '#fff').multiplyScalar(strength ?? 6), fog: false }); m.userData.ghost = true; return m }        // gives no light itself: put a lamp at its place
  const k = K[kind]; if (!k) throw Error(`there is no surface ${kind}. There are: ${Object.keys(K).join(' ')} glow`)
  const { strength: s0 = 1, scale: c0 = 1, speed = 0, sheen, clear, ...o } = k[3], c = new THREE.Color(color || k[1]), m = new THREE.MeshPhysicalMaterial({ ...o, color: map && !color ? new THREE.Color(1, 1, 1) : c, map, ...(sheen ? { sheen, sheenRoughness: .6, sheenColor: c.clone().lerp(new THREE.Color(1, 1, 1), .35) } : {}), ...(rough != null ? (o.clearcoat ? { clearcoatRoughness: rough } : { roughness: rough }) : {}), ...more })
  if (kind == 'glass') Object.assign(m, { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor })
  m.shadowSide = THREE.DoubleSide        // the near side throws shadows too, or light runs in under what stands on a table
  if (clear) m.userData.clear = clear        // the share of the exposures in which it throws a shadow
  if (o.transmission) { if (color) { m.color.set('#fff'); m.attenuationColor = c; m.attenuationDistance = more.attenuationDistance ?? .05 } }
  const u = { sB: { value: new THREE.Color(second || k[2]) }, sA: { value: new THREE.Vector4(scale ?? c0, strength ?? s0, around ? 1 : 0, speed) }, sT: time }; if (mirror) { m.userData.mirror = { value: null }; m.userData.matrix = { value: new THREE.Matrix4() }; m.userData.map = { value: null }; u.reelMirror = m.userData.map; u.mirrorMatrix = m.userData.matrix }
  m.userData.surface = u; m.onBeforeCompile = p => {
    Object.assign(p.uniforms, u); const d = `#define KIND ${k[0]}\n${mirror ? '#define REEL_MIRROR\n' : ''}`
    p.vertexShader = d + 'varying vec3 vS; varying vec3 vN0;\n#ifdef REEL_MIRROR\nuniform mat4 mirrorMatrix; varying vec4 vReelMirror;\n#endif\n' + p.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
	vN0 = normal; vS = position * vec3( length( modelMatrix[ 0 ].xyz ), length( modelMatrix[ 1 ].xyz ), length( modelMatrix[ 2 ].xyz ) );
	#ifdef USE_INSTANCING
		vS = vS * length( instanceMatrix[ 0 ].xyz ) + fract( float( gl_InstanceID ) * vec3( .618, .371, .829 ) ) * 3.;
	#endif`).replace('#include <project_vertex>', `#include <project_vertex>
	#ifdef REEL_MIRROR
		vReelMirror = mirrorMatrix * modelMatrix * vec4( transformed, 1. );
	#endif`)
    p.fragmentShader = d + p.fragmentShader.replace('void main() {', GLSL + (mirror ? 'uniform sampler2D reelMirror; varying vec4 vReelMirror;\n' : '') + 'void main() {').replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
	float sH = surface( diffuseColor.rgb, roughnessFactor, metalnessFactor ); roughnessFactor = clamp( roughnessFactor, 0., 1. );
	#if KIND > 0
		normal = bumped( normal, sH );
	#endif
	#if KIND == 15
		sF = .04 + .96 * pow( 1. - abs( dot( normal, normalize( vViewPosition ) ) ), 5. );
	#endif`).replace('#include <opaque_fragment>', `#include <opaque_fragment>
	#if KIND == 15
		gl_FragColor = vec4( outgoingLight * sF, sF );
	#endif`)
  }; m.customProgramCacheKey = () => `reel ${k[0]} ${mirror}`; return m
}
