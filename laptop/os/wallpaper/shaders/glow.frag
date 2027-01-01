#version 440
// Four soft fields of light on the ground. The grain keeps 256 steps of a color from showing as rings
layout(location=0) in vec2 qt_TexCoord0; layout(location=0) out vec4 o;
layout(std140, binding=0) uniform buf { mat4 qt_Matrix; float qt_Opacity; float wide; vec4 ground; vec4 c1; vec4 c2; vec4 c3; vec4 c4; vec4 p1; vec4 p2; vec4 p3; vec4 p4; };
vec3 put(vec3 c, vec4 tone, vec4 p) { vec2 d = (qt_TexCoord0 - p.xy) * vec2(wide, 1.); return mix(c, tone.rgb, .92 * exp(-dot(d, d) / (2. * p.z * p.z))); }
void main() {
  vec3 c = put(put(put(put(ground.rgb, c1, p1), c2, p2), c3, p3), c4, p4);
  float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(.06711056, .00583715)))) - .5; o = vec4(c + grain / 255., 1.) * qt_Opacity;
}
