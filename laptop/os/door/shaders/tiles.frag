#version 440
layout(location=0) in vec4 ink; layout(location=0) out vec4 o;
layout(std140, binding=0) uniform buf { mat4 qt_Matrix; float qt_Opacity; };
void main() { o = vec4(ink.rgb, 1.) * ink.a * qt_Opacity; }
