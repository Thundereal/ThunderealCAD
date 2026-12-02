$input v_normal, v_vpos

/*
 * SSAO depth+normal prepass fragment shader for the draws of closed
 * solids with no clip plane: the unclipped encode, with a fragment seen
 * from behind marked for the cavity pass (SOLID_MARK in
 * fc_prepass_fs.sh).
 */

#define SOLID_MARK

#include <bgfx_shader.sh>
#include "fc_prepass_fs.sh"
