#version 440
layout(location=0) in vec4 ink; layout(location=1) in float down; layout(location=0) out vec4 o;
layout(std140, binding=0) uniform buf { mat4 qt_Matrix; float qt_Opacity; float count; float wide; float mpp; float tilt; float least; vec2 at; vec2 mid; vec4 ends; vec4 tint; };
void main() { o = ink * smoothstep(ends.x, ends.y, down) * (1. - smoothstep(ends.z, ends.w, down)); }   // the same end as in comb.frag
