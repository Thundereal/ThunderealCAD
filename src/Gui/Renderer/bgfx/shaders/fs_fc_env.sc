$input v_texcoord0

/*
 * PBR environment background (PBRConfig::envBackground): draws the
 * image based lighting environment itself instead of the gradient
 * background quad, so reflective surfaces visibly mirror their
 * surroundings. Runs on the background view with the scene view/proj
 * bound (the shared fullscreen vertex shader ignores the matrices;
 * the predefined u_proj/u_invView reconstruct each pixel's world
 * direction). Orthographic cameras have no per-pixel ray fan, so a
 * fixed 45-degree virtual field of view around the view axis keeps
 * the sky gradient readable there.
 *
 * The softening (Render_PBREnvBlur) is in the cube already
 * (Render::EnvBackdrop), and the cube is no finer than it takes to show
 * that. So few texels are told apart when they are read bilinearly, each
 * a diamond on a light's fading edge, so they are read through a cubic
 * B-spline, which has no such corners: four filtered reads, whose own
 * softness the cube allows for. Render::EnvBackdrop::read is the same in
 * C++, for the tests: keep the two alike.
 *
 * It was sampled here, pixel by pixel, in three ways before. One read up
 * the mip chain drew magnified texels; 32 taps over a disc, and then with
 * a Gaussian's weight, left a streak each beside a studio light 26 times
 * the display's white, and cost a processor's own graphics 14 ms a frame.
 *
 * u_pbrParams : x = texels along a face of the cube, its margins among them
 *               (0 = the lighting's cube stands in: one read at the mip
 *               level y),
 *               w = environment intensity (same slot as the mesh lighting)
 * u_outputParams : the frame's output transform, as fs_fc_present reads
 *               it: x = 1 when this frame is linear light
 * s_texEnv    : the surroundings as a cubemap, world space
 */

#include <bgfx_shader.sh>
#include "fc_screen.sh"
#include "fc_matrix.sh"
#include "fc_color.sh"

uniform vec4 u_pbrParams;
uniform vec4 u_outputParams;
SAMPLERCUBE(s_texEnv, 1);

/// A filtered read at a place of a face's picture.
vec3 fcFace(vec3 middle, vec3 s, vec3 t, float x, float y)
{
	return textureCubeLod(s_texEnv, middle + s * x + t * y, 0.0).rgb;
}

/// The cube in a direction, through a cubic B-spline over its texels. Each
/// face's picture goes on for two texels past the face's edges
/// (Render::EnvBackdrop::Margin), so that all of them are in it.
vec3 fcBackdrop(vec3 d, float size)
{
	// The face, and the two ways along it. Which way round they grow does
	// not matter: texels and spline are the same from either end.
	vec3 a = abs(d);
	vec3 s = vec3(1.0, 0.0, 0.0);
	vec3 t = vec3(0.0, 1.0, 0.0);
	float ahead = a.z;
	if (a.x >= a.y && a.x >= a.z) {
		s = vec3(0.0, 0.0, 1.0);
		ahead = a.x;
	} else if (a.y >= a.z) {
		t = vec3(0.0, 0.0, 1.0);
		ahead = a.y;
	}
	vec3 p = d / ahead;
	vec2 place = vec2(dot(p, s), dot(p, t));
	vec3 middle = p - s * place.x - t * place.y;

	// Four texels each way as two filtered reads, between the first two
	// and the last two by their weights.
	vec2 x = (place * 0.5 + 0.5) * (size - 4.0) + 1.5;
	vec2 cell = floor(x);
	vec2 f = x - cell;
	vec2 g = 1.0 - f;
	vec2 w1 = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0;
	vec2 first = g * g * g / 6.0 + w1;
	vec2 second = 1.0 - first;
	vec2 lo = (cell - 0.5 + w1 / first) * 2.0 / size - 1.0;
	vec2 hi = (cell + 1.5 + f * f * f / (6.0 * second)) * 2.0 / size - 1.0;
	return first.y * (first.x * fcFace(middle, s, t, lo.x, lo.y)
	                + second.x * fcFace(middle, s, t, hi.x, lo.y))
	     + second.y * (first.x * fcFace(middle, s, t, lo.x, hi.y)
	                 + second.x * fcFace(middle, s, t, hi.x, hi.y));
}

// A sky changes by a few of the display's 256 levels over a whole window,
// so each level comes out as a stripe with an edge that the eye finds. The
// fraction lost in rounding to a level is put into how MANY pixels take the
// next one instead: less than half a level either way, in display numbers,
// from a pattern that is fixed to the pixels (interleaved gradient noise),
// so it stands still and the mean is the colour it was. Only here: surfaces
// carry detail of their own, and an authored background colour has to come
// out as the number it was given.
vec3 fcSpread(vec3 c, vec2 pixel)
{
	float n = fract(52.9829189
		* fract(dot(pixel, vec2(0.06711056, 0.00583715))));
	vec3 level = vec3_splat((n - 0.5) / 255.0);
	if (u_outputParams.x < 0.5 || u_outputParams.x > 1.5)
		return max(c + level, vec3_splat(0.0));
	// Linear light: the level is one of the ENCODED number, so go there
	// and back. What is brighter than the display's white keeps its light
	// (an exposure below one brings it into range), and has no level.
	vec3 spread = fcDecodeSRGB(max(fcEncodeSRGB(c) + level, vec3_splat(0.0)));
	return mix(spread, c, step(vec3_splat(1.0), c));
}

void main()
{
	vec2 ndc = fc_uvToNdc(v_texcoord0);
	vec3 dir;
	if (FC_MTX(u_proj, 2, 3) != 0.0)
		dir = vec3((ndc.x + FC_MTX(u_proj, 2, 0)) / FC_MTX(u_proj, 0, 0),
		           (ndc.y + FC_MTX(u_proj, 2, 1)) / FC_MTX(u_proj, 1, 1),
		           -1.0);
	else
		dir = vec3(ndc.x * 0.41421356, ndc.y * 0.41421356, -1.0);
	vec3 dw = normalize(mul(u_invView, vec4(dir, 0.0)).xyz);

	vec3 col;
	if (u_pbrParams.x > 0.0)
		col = fcBackdrop(dw, u_pbrParams.x);
	else
		col = textureCubeLod(s_texEnv, dw, u_pbrParams.y).rgb;
	gl_FragColor = vec4(fcSpread(col * u_pbrParams.w, gl_FragCoord.xy), 1.0);
}
