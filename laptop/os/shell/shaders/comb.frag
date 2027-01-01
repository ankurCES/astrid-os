#version 440
layout(location=0) in vec4 ink; layout(location=1) in vec2 c; layout(location=2) in float top; layout(location=3) in float down; layout(location=0) out vec4 o;
layout(std140, binding=0) uniform buf { mat4 qt_Matrix; float qt_Opacity; float count; float wide; float mpp; float tilt; float last; vec2 at; vec2 mid; vec4 ends; vec4 plain; vec4 few; vec4 much; };
void main() {
  // the edge of the top is one thin line, further from the color of the ground than the top itself, from the distance to the nearest side. It goes with the light, or what is too far away would leave its outlines
  vec2 q = abs(c); float r = max(q.y, q.x * .8660254 + q.y * .5) / .8660254, e = top * smoothstep(1. - 2.2 * fwidth(r), 1. - .8 * fwidth(r), r);
  // the ground ends before the words begin, at the same height also for a tall column
  o = vec4(mix(plain.rgb, ink.rgb + (ink.rgb - plain.rgb) * .9 * e, smoothstep(ends.x, ends.y, down) * (1. - smoothstep(ends.z, ends.w, down))), 1.) * qt_Opacity;
}
