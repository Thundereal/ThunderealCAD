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
 * The softening (Render_PBREnvBlur) is a Gaussian, not a mip level. One
 * textureCubeLod up the chain is what this used to be, and it looked
 * it: a mip is a box average of a box average, so a wide setting drew
 * a 16x16 face magnified across the window -- visible bilinear
 * diamonds, cube seams where a face's box filter never saw its
 * neighbour, and a bright sun that dimmed into a grey square instead
 * of spreading. So the direction is convolved instead, in linear
 * radiance: taps with a Gaussian's weight, as wide as the
 * lens aperture of the same setting (Render::envBlurAngle), each read
 * at a mip whose texel OVERLAPS its neighbours'.
 *
 * It was a disc with an edge, its taps laid side by side. A studio's
 * softbox is 26 times the display's white, so one tap in 32 that comes
 * over its edge is a step from grey to nearly white: the light had a
 * fringe of streaks, one for each tap. And the cube's own texels, a few
 * pixels wide each, were its saw teeth at a small setting or none, which
 * is why the Gaussian never gets narrower than they are.
 *
 * u_pbrParams : x = the Gaussian's sigma in radians (0 = one tap),
 *               y = mip level to read each tap at,
 *               z = tap count, w = environment intensity (same slot
 *               as the mesh lighting)
 * u_outputParams : the frame's output transform, as fs_fc_present reads
 *               it: x = 1 when this frame is linear light
 * s_texEnv    : GGX-prefiltered environment cubemap, world space
 */

#include <bgfx_shader.sh>
#include "fc_screen.sh"
#include "fc_matrix.sh"
#include "fc_color.sh"

uniform vec4 u_pbrParams;
uniform vec4 u_outputParams;
SAMPLERCUBE(s_texEnv, 1);

// The taps there are at any width (u_pbrParams.z): with fewer, a narrow
// Gaussian shows the cube's texels again and a wide one its own taps.
#define FC_ENV_MAX_TAPS 32

// Golden angle. Successive taps land the full turn apart, which is
// the arrangement that stays even at every prefix of the sequence --
// so stopping at any tap count still covers the disc.
#define FC_ENV_GOLDEN 2.39996323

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

	float sigma = u_pbrParams.x;
	vec3 col;
	if (sigma <= 0.0) {
		col = textureCubeLod(s_texEnv, dw, u_pbrParams.y).rgb;
	} else {
		// Any tangent frame will do -- the taps are rotationally
		// symmetric about dw -- as long as the seed axis is never
		// parallel to it.
		vec3 seed = abs(dw.y) < 0.999 ? vec3(0.0, 1.0, 0.0)
		                              : vec3(1.0, 0.0, 0.0);
		vec3 tx = normalize(cross(seed, dw));
		vec3 ty = cross(dw, tx);
		float taps = u_pbrParams.z;
		float lod = u_pbrParams.y;
		vec3 sum = vec3_splat(0.0);
		float weight = 0.0;
		for (int i = 0; i < FC_ENV_MAX_TAPS; ++i) {
			float fi = float(i);
			if (fi >= taps)
				break;
			// Evenly over a disc of three sigma, each with the weight
			// the Gaussian has there. Not one weight for all and the
			// taps thinning out: the few on the rim would then count
			// as much as any, each one a streak beside a bright light.
			float r = 3.0 * sqrt((fi + 0.5) / taps);
			float w = exp(-0.5 * r * r);
			float a = min(sigma * r, 1.5);
			float ct = cos(a);
			float st = sin(a);
			float ph = fi * FC_ENV_GOLDEN;
			vec3 d = dw * ct + (tx * cos(ph) + ty * sin(ph)) * st;
			sum += w * textureCubeLod(s_texEnv, d, lod).rgb;
			weight += w;
		}
		col = sum / weight;
	}
	gl_FragColor = vec4(fcSpread(col * u_pbrParams.w, gl_FragCoord.xy), 1.0);
}
