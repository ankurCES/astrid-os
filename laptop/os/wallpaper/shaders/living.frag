#version 440
layout(location=0) in vec3 ink; layout(location=0) out vec4 o;
void main() { o = vec4(min(ink, 1.), 1.); }
