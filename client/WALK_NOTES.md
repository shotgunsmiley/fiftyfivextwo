# Miner walk: how it works, what to tune, what changed

Godot 4.3 (gl_compatibility). The miner is a paper card (Sprite3D, upright yaw-only billboard
via `paper_sprite.gdshader`) on a `CharacterBody3D` capsule. Collision never moves with the
animation. Walk frames are baked from Gage's front/side/back turnaround by
`tools/miner_rig.py`, which cuts the drawing into a jointed paper rig (body, arms, thigh,
shin, boot) and poses it with two-bone leg IK.

## Diagnosis of the previous walk (commit 87d1b26)
- Steps were driven by *intended* speed, not actual travel: walking into a wall walked on
  the spot at full speed.
- One stride for every speed; only cadence changed.
- Body motion was a hip drop only ("legs must reach" envelope), lowest at double support,
  with no weight acceptance after contact, no pelvis shift over the planted foot, and arms
  that used the leg's own curve (read as stiff, metronomic).
- Swing clearance was ~2 cm at mid-swing (toes looked close to dragging).
- Sharp reversals turned the body around a planted foot while walking (skating arc).
- No lean on starting or braking; camera position was smoothed separately from the body.

## Changes
- Steps from travel after collision, relative to the floor (`get_platform_velocity`).
  Pushing a wall finishes the step and stands; sliding along a wall turns to face the slide.
- Two strides (`slow`, `walk`) on one shared phase; switches mid-walk with hysteresis.
- Gait (both strides): contact with toe up, knee give just after contact (~1% height),
  rise over the planted foot, heel lift at push-off, swing foot clears ~2.6 cm (walk),
  eased placement, 1/12 of the loop with both feet down per step.
- Pelvis shifts over the planted foot in back/front views; shoulders counter-roll so the
  head stays steady; arms swing on their own curve, trailing the legs.
- Start: the first lift eases in by distance travelled (input is never delayed).
  Stop: finish the step on a passing pose, feet come together with a small weight drop.
  Reversal over 120 degrees: finish the step, pivot in place, step off.
- Lean: ground-anchored shear in the profile view (boots can't lift), forward when
  speeding up, small recovery when braking.
- Camera follows position directly (no second smoothing); yaw still trails the heading.
- Village boxes in the walking band now have colliders.
- Gait lab (`-- lab`) with grid, wall, contact markers, stationary and chase cameras.

## Tuning
Bake time (`tools/miner_rig.py`, re-run after changing): `GAITS` (R stride, LIFT,
ACCEPT knee give, SWAY pelvis), `STANCE`, `ACCEPT_AT`, `ARM_LAG`, `ARM_SIDE`, `ARM_FB`,
`SETTLE_DIP`, `HEAD_STEADY`, `DEPTH_K` (must equal camera up/back).
Run time (`miner.gd` exports): walk_speed, accel, slow_below / walk_above, turn_rate,
pivot_angle_deg, pivot_time, view_margin_deg, lean_*, start_ease_m, settle_time,
blocked_ratio. Camera (`chase_camera.gd`): back, up, follow_time, hold_angle, zoom limits.

## Limits
- Flat card: lateral foot spacing isn't drawn in perspective in the profile view; contact
  markers therefore check travel-direction drift only.
- Frames are quantised to 24 per loop (max contact error about 1.8 cm at the walk stride).
- Cadence jumps when the stride switches (slow 0.59 m, walk 0.84 m per loop).
- No slopes in the game yet; no running gait (not needed at current speeds); no tool held.
