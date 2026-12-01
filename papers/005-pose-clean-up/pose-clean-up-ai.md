---
goalside: 0.2.0
history:
- date: 2026-11-19
  event: published
- date: 2026-11-29
  event: revised
- date: 2026-12-01
  event: revised
---

# Body horror: Finding thresholds and order for the adjustment of SkillCorner open body pose data

**Why study this?:** It's been established (in ['Do my legs look long in this?': Identifying and addressing inconsistencies in SkillCorner open body pose data](../003-engagement-pose-checks/pose-checks-and-smoothing-on-engagements-ai.md)) that the open Skillcorner pose data needs to be adjusted, but it is not yet clear which methods of smoothing or processing the data will be best.

---

## Abstract

SkillCorner's body pose is derived from broadcast footage (like its conventional tracking data). An earlier blog-paper established that the pose data carries several forms of measurement error, as is common for pose estimated from a single camera: joint positions vary slightly from frame to frame, bone lengths vary, and there are occasional large errors. This blog-paper sets out a five-step clean-up process:

1. drop 'collapsed' frames;
2. drop large glitches;
3. fill short gaps;
4. fit each player's bone lengths;
5. smooth.

The steps work sequentially, each on the output of the one before. Eleven variants of the whole sequence are scored on four checks:

- how much limb joints and angles zigzag between frames;
- how far bones stray from each player's usual lengths;
- how many passes have an implausibly fast kicking foot, since, as a heuristic, a pass's kicking foot is expected to stay below a ceiling speed;
- how many 'planted foot' shots have an implausibly slow kicking foot, since a shot's kicking foot is expected to stay above a floor speed, so a shot below it suggests real movement smoothed away.

The data in this study comes from two A-League matches, Match A (Brisbane Roar v Perth Glory, ID 1925299, 2024-12-21) and Match B (Sydney FC v Adelaide United, ID 1996435, 2025-02-01), captured at 25 frames per second. Its base sample is every outfield player in 394 random three-second windows of open play: 6,458 player-windows and 429,829 frames with pose. Stress tests use 1,012 passes, 21 'planted foot' footed shots, and frames surrounding 24 close engagements from the earlier blog-paper. Sampling these windows and moments, rather than cleaning and scoring every frame of both matches, keeps each comparison quick to run and the scope small, while still drawing on open play from across both matches.

The chosen clean-up:

1. drops collapsed frames;
2. drops a joint from a frame when its movement from the frames either side is more than 3.5 times the 99th percentile of that movement across the sample;
3. fills gaps of up to 2 frames linearly;
4. fits each player's bone lengths;
5. smooths with a 5-frame Savitzky–Golay filter, which replaces each position with the value of a quadratic fitted to the frames around it.

The smoothing window and the glitch threshold are set as far as the shots allow, since a longer window or a lower threshold puts more shots under the floor. The clean-up cuts the 99th-percentile limb zigzag to about a third of raw, while slowing the median shot's kicking foot by about 1m/s, but it leaves most of the large errors at close range in place, so measures taken at close range need checks of their own. It is the `WORKING_METHOD` of `goalside v0.2.0`'s `clean_pose` function.

Two further findings:

- **Measurement error is present across the data, but larger where players are close together.** The largest limb zigzag in a frame has a median of 12.6cm over all frames and 20.9cm in frames within 1m of another player, and a 99th percentile of 95cm and 152cm.
- **Fitting bone lengths before smoothing improves on smoothing alone.** Smoothing alone leaves bone lengths almost as variable as in raw pose data, and fitting first also lowers the 99th-percentile limb zigzag at close range from 57.0 to 51.0cm. Bone lengths measured over a player's first 10 seconds on screen serve almost as well as bone lengths measured over the whole match.

## Definitions

**Pose frame.** One of SkillCorner's pose samples, at 25 frames per second. Tracking and events are at 10 frames per second, and a tracking frame is converted to a pose frame by `pose_frame = 2.5 × tracking_frame`, rounding half up (`goalside`'s `pose_frame` function), so tracking frame 2000 is pose frame 5000.

**Root.** The `midHip` joint. Every motion check below measures joints relative to it, so that the player running across the pitch does not count as joint motion.

**Collapsed frame.** A frame whose joints all lie within 0.3m of each other. Such a pose has no meaningful bone lengths or angles.

**On-screen frame.** A frame in which all 29 joints are present and the pose is not collapsed. Bone lengths and the normal range below are measured on on-screen frames.

**Raw pose data.** SkillCorner's pose data with only collapsed frames removed. The method named `raw` in every table is this.

**Body part.** The checks group SkillCorner's 29 joints into five parts:

- head (nose, eyes, ears);
- trunk (neck, shoulders, hips);
- knees and elbows;
- ankles and wrists;
- feet and hands (heels, big and small toes, thumbs, and little fingers).

**Zigzag.** For a joint's position relative to the root on consecutive frames t − 1, t, and t + 1, the length of the second difference: |p(t+1) − 2p(t) + p(t−1)|, in metres. It is near zero when a joint moves steadily, and large when it goes one way and comes back.

**Limb zigzag.** Per frame, the largest zigzag over the knees, ankles, elbows, wrists, big toes, and heels on both sides, in cm.

**Angle zigzag.** The same second difference taken on the knee and elbow angles, in degrees. Per frame, the largest over the four.

**Jump.** For a joint's position relative to the root, the distance moved since the previous frame times 25, in m/s.

**Error radius and error ratio.** SkillCorner gives each joint a `p90_mae_cm`, a radius within which, according to its [body pose README](https://github.com/SkillCorner/opendata/blob/master/data/bodypose/README.md), 90% of estimated key points sit. The error ratio is a joint's error radius divided by the median of that joint's error radius over the player's on-screen frames.

**Normal range.** The upper end of the movement normally seen in the data, measured separately for each body part as the 99th percentile of a glitch check's values (zigzag, jump, or error ratio) in raw pose data. The values come from every on-screen frame of the general sample and from the passer's pose around each classified pass (section 2.3), so that fast, sharp, and crowded movement and kicks are all part of what counts as normal. The error ratio's range comes from the general sample alone, because the pass windows are loaded without error radii.

**Glitch.** A joint in a frame whose zigzag or jump is more than k times its body part's normal range, where k is a multiple chosen in section 3.2 (3.5 in the chosen clean-up). The error-ratio check is not used (section 3.2).

**Gap.** A run of consecutive frames in which a joint is missing, whether SkillCorner left it out or a step of the clean-up dropped it.

**Usual bone length.** For one player in one match, the median length of a bone over a set of on-screen frames, the _bone source_ (section 3.4). Unless stated otherwise, the source is every on-screen frame of the match.

**Bone consistency.** Per frame, the largest relative difference of a bone from its usual length, |length ÷ usual − 1| as a percentage, over a set of bones. It is reported for two sets:

- _thighs, shins, and upper arms_, the six long limb bones;
- _foot bones_, the six bones from each ankle to its heel and toes, reported apart because a foot bone is only 5–20cm long, so an error of a few centimetres is a large share of it.

**Movement type.** Each pose frame takes the labels of the tracking frame it falls in (`goalside`'s `tracking_frame` function, `pose_frame ÷ 2.5` rounded down), so pose frames 5000 to 5002 take the labels of tracking frame 2000. The labels come from tracking, which SkillCorner's [body pose README](https://github.com/SkillCorner/opendata/blob/master/data/bodypose/README.md) states is generated separately from pose, so a pose error cannot decide them. Speed, acceleration, and turn rate come from `goalside`'s `with_movement` function, given detected positions only. Acceleration is the rate of change of speed, the second difference of position over the two tracking frames either side projected on the direction of travel, and turn rate is the rate of change of that direction, used here as its size in °/s and undefined below 1m/s.

- **Active:** |acceleration| above 1.30m/s², or turn rate above 34.9°/s. These are the 80th percentiles of each over the general sample's player-frames.
- **Ordinary:** a frame with a known acceleration that is not active.
- Frames tracking cannot label are neither ordinary nor active.

Neither pose errors nor the pose clean-up can change a frame's label. Tracking has errors of its own, which differencing amplifies: the 99th percentile of |acceleration| over each match's tracking is 3.6–3.7m/s², within what players do, but its largest values reach 34m/s², which no player does, so some frames are labelled active by tracking noise.

**On the ball.** The player is the one in possession at that frame (`possession_player_id` in the `skillcorner.pose_frames` table).

**Close.** Another player's detected tracking position is within 1m.

**Open play.** A tracking frame inside a phase of play whose in-possession phase type is not `set_play`. Phases are matched on period as well as frame, because the last phase of each first period runs past the period's end into frame numbers of the second.

**Engagement close frames.** A stress-test set of defenders' frames from the earlier blog-paper on these matches (['Do my legs look long in this?'](../003-engagement-pose-checks/pose-checks-and-smoothing-on-engagements-ai.md)). They run from 25 pose frames before the start frame to 24 after the end frame of its 24 close engagements: on-ball engagements in open play at the defending team's last line that ended in a regain, in which the defender's pose is complete from the start frame to the end frame, and in which the defender's nearest foot joint came within 1m of the ball or the two players' hips came within 1m of each other.

**Kick frame and kicking foot.** For a pass or shot, the possession's `frame_end` as a pose frame. The foot point is the mean of the ankle, heel, big toe, and small toe. The `classify_kicking_foot` function in this paper's `samples.py` names the kicking foot only when two signals agree:

- over the five frames around the kick frame, one foot moves at least twice as fast as the other;
- in the player's facing direction at the kick, that foot travels further forward from 3 frames before to 1 after.

**Peak foot speed.** The kicking foot point's largest horizontal frame-to-frame speed from 3 frames before the kick frame to 3 after, in m/s.

**Pass ceiling.** A guide speed of 15m/s for a pass's kicking foot, above which a pass is taken to suggest noise left in the pose data. It is a heuristic guided by the kicking literature rather than a measured limit, and some real passes may exceed it (section 5.5). It was set at half of a rough ceiling for a shot's foot speed, 30m/s, which is the highest ball speed in [Kryger et al. (2019)](https://lida.sport-iat.de/dfb/Record/4055630?lng=en), 30m/s, divided by the lowest ball-to-foot speed ratio reported across instep-kick studies, 1.06 ([Kellis and Katis, 2007](https://pmc.ncbi.nlm.nih.gov/articles/PMC3786235/)), then rounded.

**Shot floor.** A guide speed of 8m/s for a shot's kicking foot, below which a shot is taken to suggest over-smoothing. Like the pass ceiling, it is a heuristic guided by the literature, and a real, soft shot could fall below it. It was set from the slowest ball speed in [Kryger et al. (2019)](https://lida.sport-iat.de/dfb/Record/4055630?lng=en), 12m/s from a skilled player's 70 shots, divided by a ball-to-foot speed ratio from the 1.06–1.65 range reported across instep-kick studies ([Kellis and Katis, 2007](https://pmc.ncbi.nlm.nih.gov/articles/PMC3786235/)). That gives a foot speed of 7.3–11.3m/s, and the floor was set at 8m/s, towards the lower end.

**Jitter line.** For the gap test in section 3.3, how far raw joints sit from the cleaned path of the same, intact stretch: the 90th percentile of that distance per body part, in cm.

**Savitzky–Golay smoothing.** Each joint coordinate, within each run of frames where the joint is present, is replaced by the centre value of a polynomial fitted by least squares to the `window` frames around it. The polynomial is of degree 2, and frames near a run's ends take the polynomial fitted to the run's first or last `window` frames. Runs shorter than the window are left as they are.

## 1. The problems with the data

Measurement error is present in every kind of frame in the sample, as is common in pose data estimated from video, and it is larger where players are close together. The sample is drawn from open play (section 2.3), so set pieces are not measured here. Table 1a splits the general sample's raw pose data by movement type (ordinary and active) and Table 1b by flag (on the ball, close, and the engagement close frames), each giving several indications of error: how much the limbs and the knee and elbow angles zigzag, and how far the bones stray from their usual lengths. A frame carries a movement type and may also carry a flag, so the flagged frames of the general sample are counted in Table 1a too. Both tables pool the two matches. Figure 1 (`outputs/fig1-raw-problems.png`) shows the same by match, and the two matches agree within a few points on every measure.

**Table 1a.** Raw pose data by movement type, all outfield players in open play, pooled across Match A and Match B. Each frame has one limb zigzag value, the largest zigzag among its limb joints, and one angle zigzag value, the largest among its knee and elbow angles; the table gives the median and 99th percentile of those per-frame values over the frames in each row. Bone consistency is likewise the per-frame worst bone, for thighs, shins, and upper arms (long limb bones) and for the foot bones.

<table>
<thead>
<tr><th rowspan="2">frame set</th><th rowspan="2">frames measured</th><th colspan="2">limb zigzag (cm)</th><th colspan="2">angle zigzag (°)</th><th colspan="2">long limb bones off usual length (%)</th><th colspan="2">foot bones off usual length (%)</th></tr>
<tr><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th></tr>
</thead>
<tbody>
<tr><td>all</td><td>415,963</td><td>12.6</td><td>95.4</td><td>11.7</td><td>95.6</td><td>6.8</td><td>32.2</td><td>8.5</td><td>121</td></tr>
<tr><td>ordinary</td><td>276,030</td><td>11.8</td><td>86.7</td><td>10.9</td><td>87.3</td><td>6.6</td><td>27.0</td><td>8.0</td><td>92</td></tr>
<tr><td>active</td><td>130,790</td><td>14.3</td><td>104.5</td><td>13.6</td><td>104.3</td><td>7.3</td><td>34.6</td><td>9.6</td><td>143</td></tr>
</tbody>
</table>

**Table 1b.** Raw pose data by flag, the same measures. The engagement close frames are a separate sample of defenders (Definitions), not a subset of the general sample.

<table>
<thead>
<tr><th rowspan="2">frame set</th><th rowspan="2">frames measured</th><th colspan="2">limb zigzag (cm)</th><th colspan="2">angle zigzag (°)</th><th colspan="2">long limb bones off usual length (%)</th><th colspan="2">foot bones off usual length (%)</th></tr>
<tr><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th></tr>
</thead>
<tbody>
<tr><td>on the ball</td><td>9,173</td><td>17.6</td><td>102.4</td><td>16.0</td><td>98.2</td><td>8.0</td><td>28.0</td><td>10.6</td><td>95</td></tr>
<tr><td>close</td><td>9,541</td><td>20.9</td><td>151.8</td><td>19.9</td><td>147.3</td><td>8.9</td><td>63.7</td><td>13.3</td><td>399</td></tr>
<tr><td>engagement close</td><td>2,697</td><td>27.0</td><td>161.0</td><td>25.3</td><td>145.0</td><td>10.9</td><td>66.2</td><td>17.6</td><td>416</td></tr>
</tbody>
</table>

In both tables the frames measured are for limb zigzag, which needs a frame either side. The bone columns count slightly more frames.

The pose data has five problems:

- **Jitter.** In the median frame, a limb joint zigzags by 12.6cm within 0.08s (three frames). At the 99th percentile it is 95cm.
- **Bones that change length.** In the median frame the worst of the six long limb bones is 6.8% off the player's usual length, and the worst foot bone 8.5%.
- **Large errors, concentrated at close range.** A joint's movement from the frames either side (its zigzag or its jump) is above the 99th percentile of that movement across the whole sample for 0.97% of joints in ordinary frames, 1.81% in active frames, 6.43% in close frames, and 7.43% in engagement close frames. Such movement is therefore 6.6 times as common within 1m of another player as in ordinary movement.
- **Collapsed and missing frames.** Collapsed frames (frames in which all of a player's joints lie within 0.3m of each other) are a specific form of measurement error that is easy to miss, because the frame has joints and so does not look like missing data, but it holds no usable pose. They are rare: 0.04% of present joints in all frames, 0.15% in close frames, and 0.11% in engagement close frames are in one. Between a sampled player's first and last pose frame in a window, 2,108 of 200,127 frames (1.05%, Match A) and 2,090 of 233,900 (0.89%, Match B) have no pose data. Single joints can also be missing within a frame.
- **Implausibly fast feet at passes.** In raw pose data, 8.3% of the 1,012 classified passes have a kicking foot faster than the 15m/s pass ceiling (half a rough ceiling for a shot's kicking foot, taken from the fastest ball speeds in the kicking literature): 8.2% (Match A) and 8.4% (Match B).

## 2. The order of the adjustments, and the checks

This section summarises what the analysis code does; Appendix B describes the code itself.

### 2.1 The sequence

The order of the adjustments could change the result as much as their settings do if each step works sequentially. If pose were smoothed before glitches were dropped, for example, each large error from a glitch would be spread over its neighbouring frames, so the later glitch check may see several moderate errors instead of identifying a major glitch.

Each adjustment stage is targeted at one problem.

**Table 2.** The clean-up sequence (`goalside`'s `clean_pose` function).

| Step | What it fixes | What it may inadvertently damage | What it receives |
| ------------------------ | -------------------------------------------- | ------------------------------------------------------------------------- | ----------------------------- |
| 1. drop collapsed frames | poses with no usable lengths or angles | - | raw SkillCorner pose |
| 2. drop glitches | single joints far outside real movement | the fastest real movement, such as a kick, if the threshold is too low | pose without collapsed frames |
| 3. fill gaps | short holes left by SkillCorner or steps 1–2 | invents motion if a gap is too long | pose with holes |
| 4. fit bone lengths | bones that change length | adds frame-to-frame jumps, because each frame's correction is independent | filled pose, not yet smoothed |
| 5. smooth | jitter, and the fit's jumps | the peaks of real movement, if the window is too long | fitted pose |

The order is fixed for four reasons:

- **Glitches are dropped before smoothing,** because smoothing spreads a large error over its neighbours rather than removing it. The glitch checks therefore run on pose that has not been smoothed.
- **Filling comes before smoothing,** because smoothing works within runs of present frames and leaves runs shorter than its window untouched. Filling a 1- or 2-frame hole joins two runs into one that can be smoothed.
- **The bone fit comes before smoothing,** so that we can smooth out jumps that fitting to bone lengths can introduce. Fitting after smoothing ends with exact bone lengths but leaves those jumps in the final pose data. Section 3.4 compares both orders, and `goalside`'s `CleanMethod` keeps both (its `fit_order` setting).
- **Collapsed frames go first,** because every later step measures lengths, angles, or motion, and a collapsed frame has none.

### 2.2 The checks

Four checks score the output of the whole sequence. Each checks for a different kind of issue:

- **Limb and angle zigzag** checks for noise left in. It is reported for each movement type and flag, and on the engagement close frames.
- **Bone consistency** checks for bone-length error. It is measured against the usual lengths from all on-screen frames, the same for every method, and on the pose data before any fit that comes after smoothing, since that fit makes every length match by construction. For a fit before smoothing it therefore measures how far smoothing moves the bones off their fitted lengths again.
- **Passes over the 15m/s ceiling** suggest noise left in the kicking foot.
- **Shots under the 8m/s floor** suggest over-smoothing, or real kick movement dropped as a glitch.

Because the steps work sequentially, the settings were measured in the same order:

- the glitch thresholds on raw pose data, since glitch dropping runs before any smoothing;
- the gap limit by filling gaps and then passing the result through the bone fit and smoothing, so that it reflects the final output;
- the bone lengths on raw on-screen frames.

Every check was then run on the whole sequence, so a setting chosen for one step is also judged by what it does after the steps that follow it. Every number in sections 3 and 4 comes from one run on the final settings (Appendix B).

It's important to remember that there is no ground truth for the pose data to be assessed against: the checks are proxies or approximations of what we would likely expect from this data. No single check decides the method, because the checks pull in different directions: a longer smoothing window, for example, lowers zigzag but puts more shots under the floor. The chosen settings are therefore a judgement of where each such trade-off is acceptable (section 5).

### 2.3 The samples

The data is SkillCorner's open data for Match A and Match B, as `goalside v0.2.0` converts it into the `skillcorner.pose`, `skillcorner.pose_frames`, `skillcorner.tracking`, `skillcorner.dynamic_events`, `skillcorner.phases_of_play` and `skillcorner.match_players` tables, each at schema version 1. `goalside` is the Python package that downloads SkillCorner's open data and converts it into typed Parquet tables, and a named, numbered schema version fixes each table's columns and types. The engagement close frames come from the earlier blog-paper's first stage, which reads the same tables (Appendix B).

**Table 3.** The samples, per match.

| Sample | Match A | Match B | Used for | Leaves out |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- | ------------------------------------------------- | ------------------------------------------ | ----------------------------------------------------------------------------------------- |
| **General sample:** 200 random, non-overlapping 3s windows of open play per match, every outfield player with pose in them | 198 windows with pose, 3,055 player-windows, 198,019 frames with pose | 196 windows, 3,403 player-windows, 231,810 frames | the base for every check; the normal range | goalkeepers, set pieces, minutes with no broadcast pose, players the camera does not show |
| … of which ordinary / active frames | 127,419 / 63,981 | 156,922 / 70,886 | | |
| … on the ball / close frames | 4,990 / 3,985 | 4,442 / 5,931 | | |
| **Passes:** footed passes whose kicking foot is classified, with the passer's pose 15 frames either side | 535 of 866 | 477 of 843 | the normal range; the pass ceiling | passes whose foot is unclear |
| **Shots:** 'planted foot' footed shots (possessions ending in a shot, headers excluded) whose kicking foot is classified, same windows | 10 of 24 | 11 of 28 | the shot floor; the glitch multiple | shots struck on the run, where both feet move fast; headers |
| **Engagement close frames** | 1,509 frames, 14 engagements | 1,188 frames, 10 engagements | stress test at close range | everyone but the defender |
| **Every on-screen frame of every player** | 32 players | 30 players | bone lengths and their sources | — |
| **Clean stretches:** runs of 21 or more frames from the general sample with complete pose and no glitch at the default thresholds, labelled at their centre | 1,500 ordinary of 4,238; 1,500 active of 1,951 (pooled) | | the gap limits | frames with glitches, kicks |

Shots are kept out of the normal range so that they can test it. Of the 52 footed shots, 51 have complete pose from 3 frames before the kick to 2 after. Of those, 28 fail the speed signal and 17 the forward-travel signal, which leaves the 21 that both signals classify (`shot_selection.parquet`). The shots left out are mostly struck on the run, where the standing foot is moving fast too.

## 3. The adjustments

### 3.1 Dropping collapsed frames

Collapsed frames, in which all of a player's joints lie within 0.3m of each other, are automatically dropped as a form of missing data. They are rare: 0.04% of present joints over all frames, and 0.11% in engagement close frames, are in one.

### 3.2 Dropping glitches

A glitch is a joint whose movement between frames is far larger than the movement normally seen in the data. To decide what counts as far larger, the normal range is measured first: for each body part, the 99th percentile of the zigzag and of the jump in raw pose data, over every on-screen frame of the general sample and the pass windows (Table 4). A joint is then dropped from a frame when its zigzag or jump in that frame is more than a multiple k of its body part's normal range.

**Table 4.** Normal range, raw on-screen pose of the general sample and the 1,012 pass windows, pooled across Match A and Match B (`normal_range.json`).

| Body part | Zigzag, 99th percentile (m) | Jump, 99th percentile (m/s) | Error ratio, 99th percentile |
| -------------- | --------- | --------- | ----------- |
| head | 0.318 | 4.97 | 2.60 |
| trunk | 0.237 | 3.69 | 2.60 |
| knees, elbows | 0.347 | 5.67 | 2.58 |
| ankles, wrists | 0.552 | 8.98 | 2.39 |
| feet, hands | 0.666 | 10.86 | 2.31 |

The multiple k therefore sets how much larger than normal a joint's movement relative to the frames either side must be before the joint is dropped. Table 5 gives what each k flags. A kick counts as flagged when any of the kicking foot's four joints or the kicking knee is flagged within three frames of the kick frame.

**Table 5.** Joints and kicks flagged at k times the normal range, zigzag and jump checks, pooled across Match A and Match B (`glitch_k.parquet`). Joint shares are of joints present in raw pose data.

<table>
<thead>
<tr><th rowspan="2">multiple k of the normal range</th><th colspan="2">kicks with the kicking leg flagged</th><th colspan="6">joints flagged (% of present joints)</th></tr>
<tr><th>shots (of 21)</th><th>passes (of 1,012)</th><th>all frames</th><th>ordinary</th><th>active</th><th>on the ball</th><th>close</th><th>engagement close</th></tr>
</thead>
<tbody>
<tr><td>1</td><td>18</td><td>452</td><td>1.34</td><td>0.97</td><td>1.81</td><td>1.60</td><td>6.43</td><td>7.43</td></tr>
<tr><td>1.5</td><td>11</td><td>140</td><td>0.42</td><td>0.29</td><td>0.59</td><td>0.46</td><td>2.57</td><td>3.13</td></tr>
<tr><td>2</td><td>3</td><td>49</td><td>0.16</td><td>0.11</td><td>0.23</td><td>0.18</td><td>1.08</td><td>1.50</td></tr>
<tr><td>3</td><td>2</td><td>8</td><td>0.03</td><td>0.02</td><td>0.04</td><td>0.03</td><td>0.21</td><td>0.36</td></tr>
<tr><td><b>3.5</b></td><td><b>0</b></td><td><b>1</b></td><td><b>0.01</b></td><td><b>0.01</b></td><td><b>0.02</b></td><td><b>0.01</b></td><td><b>0.11</b></td><td><b>0.22</b></td></tr>
<tr><td>4</td><td>0</td><td>1</td><td>0.01</td><td>0.00</td><td>0.01</td><td>0.01</td><td>0.06</td><td>0.12</td></tr>
</tbody>
</table>

Figure 5 (`outputs/fig5-glitch-thresholds.png`) plots the same table.

At k = 1, 18 of 21 shots have a flagged kicking leg. That is the 99th percentile working as defined: 1% of real joint-frames exceed it, and a kick is among the fastest movements a player makes. Passes are in the range's sample, but they are 31 frames each against 430,000 frames of general play, so they barely move a 99th percentile.

The chosen multiple is 3.5, the lowest of those tested at which no shot is flagged; at 3, 2 of 21 shots were. In absolute terms the thresholds at 3.5 are:

- zigzag: 1.11m (head), 0.83m (trunk), 1.21m (knees and elbows), 1.93m (ankles and wrists), and 2.33m (feet and hands);
- jump, relative to the hips: 17.4, 12.9, 19.8, 31.4, and 38.0m/s in the same order.

SkillCorner also gives each joint an estimate of its own position error (the error radius), and a third check could drop joints whose estimate is unusually high for that player (the error ratio). That check is not used, because the earlier blog-paper found the error radius raised on only 28.4% of the frames its zigzag check flagged, so it misses most of the errors that the movement checks find. Table 4 still gives its normal range, so that the check can be switched on in the code.

At k = 3.5, glitch dropping removes only 0.01% of joints over all frames and 0.11% in close frames, so a clean-up with dropping and filling scores within 1.4 points of smoothing alone on every check (Table 9). Most joints with movement between about one and 3.5 times the normal range are therefore left in the data, and these are concentrated at close range (Table 5). Smoothing does not remove such an error: it averages it with the frames either side, so a single large error becomes a smaller one spread over several frames.

### 3.3 Filling gaps

The gap limit was set by deleting frames from clean stretches and filling them. From each stretch, 1 to 8 consecutive frames were deleted from the middle. The stretch, with 10 frames either side, was then filled and cleaned by the steps after filling: the bone fit before smoothing, then 5-frame smoothing. The _fill error_ is the distance between each filled joint and the same method's output on the intact stretch. It therefore measures what the gap does to the final pose data. The aim is a fill error below the jitter line, which measures the noise already present in the same stretches, so that a filled gap adds no more error than the data carries anyway.

**Table 6.** Fill error of a linear fill, and the jitter line, 90th percentiles in cm, pooled across Match A and Match B, 1,500 clean stretches per movement type (`gap_limits/`).

<table>
<thead>
<tr><th rowspan="3">body part</th><th colspan="4">ordinary movement</th><th colspan="4">active movement</th></tr>
<tr><th rowspan="2">jitter line (cm)</th><th colspan="3">fill error (cm), gap of</th><th rowspan="2">jitter line (cm)</th><th colspan="3">fill error (cm), gap of</th></tr>
<tr><th>1 frame</th><th>2 frames</th><th>3 frames</th><th>1 frame</th><th>2 frames</th><th>3 frames</th></tr>
</thead>
<tbody>
<tr><td>head</td><td>5.0</td><td>2.3</td><td>3.8</td><td>5.2</td><td>5.9</td><td>2.6</td><td>4.7</td><td>5.9</td></tr>
<tr><td>trunk</td><td>3.6</td><td>2.1</td><td>3.6</td><td>4.8</td><td>4.1</td><td>2.5</td><td>4.4</td><td>5.6</td></tr>
<tr><td>knees, elbows</td><td>4.3</td><td>2.6</td><td>4.8</td><td>6.9</td><td>5.2</td><td>3.1</td><td>5.9</td><td>7.9</td></tr>
<tr><td>ankles, wrists</td><td>6.0</td><td>3.5</td><td>6.7</td><td>10.0</td><td>7.0</td><td>4.3</td><td>8.5</td><td>11.6</td></tr>
<tr><td>feet, hands</td><td>6.7</td><td>4.0</td><td>8.1</td><td>12.2</td><td>7.9</td><td>5.0</td><td>10.0</td><td>13.8</td></tr>
</tbody>
</table>

Figure 4 (`outputs/gap_limits/gap-limits.png`) plots the error against gap length up to 8 frames, with the jitter line.

The longest gap whose error stays within the jitter is:

- 2 frames for the head in ordinary movement, and 3 in active movement;
- 2 frames for the trunk in ordinary movement, and 1 in active movement;
- 1 frame for everything else.

The head's and the trunk's limits sit close to the jitter line, so a small change to the sample moves them by a frame: each of this paper's revisions changed some frames' movement labels (Revisions), and each moved the head's limits.

Over 2 frames, the fill error stays below the jitter line for the head, and for the trunk in ordinary movement. It is 5% over it for the trunk in active movement (0.2cm), 10–21% over for the knees, elbows, ankles, and wrists, and 21–28% over for the feet and hands, with the higher end of each range in active movement.

A cubic fill is no better than a linear one: its limits are the same, or one frame shorter for the head in active movement and the trunk in ordinary movement.

The chosen limit is 2 frames, filled linearly, for every body part. For most body parts the extra error over the jitter line is small, and only the feet and hands, and the ankles and wrists in active movement, reach a fifth over it or more, which was judged acceptable for the gain of joining runs that smoothing could not otherwise reach.

In the final method, filling adds back 0.11% of joints over all frames, 0.18% in close frames, and 0.28% in engagement close frames. The glitch step drops fewer than that (0.01%, 0.11%, and 0.22%), so most filled joints close holes that were already in SkillCorner's data or that dropping collapsed frames left, rather than holes left by dropped glitches.

### 3.4 Fitting bone lengths

The fit walks the skeleton's tree from the root. It moves each joint along its bone so that the bone takes the player's usual length, keeping the bone's direction (`goalside`'s `fit_bone_lengths` function). Three placements were compared:

- no fit;
- after smoothing;
- before smoothing.

All three used lengths from every on-screen frame.

**Table 7.** The bone fit's placement, 5-frame smoothing with dropping and filling, pooled across Match A and Match B. Both measures are 99th percentiles of the per-frame values.

<table>
<thead>
<tr><th rowspan="2">bone fit</th><th colspan="3">limb zigzag (cm)</th><th colspan="2">bone consistency (%)</th></tr>
<tr><th>all frames</th><th>close</th><th>engagement close</th><th>long limb bones</th><th>foot bones</th></tr>
</thead>
<tbody>
<tr><td>none</td><td>36.9</td><td>57.0</td><td>60.2</td><td>30.5</td><td>98.1</td></tr>
<tr><td>after smoothing</td><td>37.9</td><td>61.1</td><td>68.0</td><td>0 by construction (30.5 before it)</td><td>0 by construction (98.1)</td></tr>
<tr><td><b>before smoothing</b></td><td><b>34.4</b></td><td><b>51.0</b></td><td><b>57.1</b></td><td><b>14.8</b></td><td><b>33.2</b></td></tr>
</tbody>
</table>

The "all frames" column is from `general_consistency.parquet`. Figure 2 shows it with the engagement close frames.

A fit sets every bone to its usual length, so the bone columns of Table 7 do not test whether fitting works; for the fit before smoothing they show how far smoothing moves the bones off again. Fitted after smoothing, the bones end at their usual lengths, but the frame-by-frame corrections raise close-range zigzag by 4cm.

Fitted before smoothing, they end near their usual lengths rather than at them, 14.8% off for the long limb bones and 33.2% for the foot bones at the 99th percentile, and close-range zigzag falls by 6cm compared with no fit. That fall in zigzag is the result the fit does not give by construction, and it comes about because an arm or leg pulled out of shape in one frame is pulled back before smoothing averages it into its neighbours. The chosen placement is before smoothing. Figure 3 (`outputs/fig3-bone-consistency.png`) shows bone consistency for every method.

The bone lengths can be measured from different sets of frames, the bone sources, which differ in what they need before the lengths exist. That matters for a pipeline that would clean pose data as it is read. Each source was compared with the lengths measured over all on-screen frames, over each player's limb bones: thighs, shins, upper arms, and forearms.

**Table 8.** Bone sources, 62 player-matches (32 in Match A, 30 in Match B), pooled. The difference is each player's median over limb bones of |length ÷ all-frames length − 1|. The table gives its median and 90th percentile over players. The spread is the interquartile range of the per-frame lengths in the source's frames over their median, a median over limb bones and then over players (`bone_sources.parquet`). The ordinary-movement source covers only the 34 player-matches of defenders in paper 003's engagements, with a median of 38 frames each.

| Bone source | What it needs | Difference from all on-screen frames, median over players | Difference from all on-screen frames, 90th percentile over players | Spread, median over players |
| ------------------------------------------------------------- | ----------------------------------------------- | --------------------------------------------------------- | ------------------------------------------------------------------ | ------ |
| all on-screen frames | the whole match's pose | 0 (reference) | 0 | 6.9% |
| tracking speed 2–4m/s | the whole match's tracking, with speed computed | 1.5% | 2.1% | 6.3% |
| tracking speed 0–2m/s | the same | 1.7% | 2.2% | 6.3% |
| first 10s on screen | only the pose data read so far | 1.9% | 3.6% | 6.6% |
| a random 10s on screen (5 draws per player) | the whole match's pose | 2.1% | 3.7% | 5.7% |
| tracking speed 0–1m/s | the whole match's tracking | 2.2% | 2.9% | 6.2% |
| ordinary movement (defenders' 25 frames before an engagement) | the Dynamic Events data and paper 003's engagements, the whole match | 2.2% | 4.6% | 7.5% |

Figure 6 (`outputs/fig6-bone-sources.png`) plots the median difference.

Every source lands within about 2% of the whole-match lengths for most players. Lengths from the first 10 seconds on screen, the only source that needs nothing beyond the pose data already read, give final pose data that scores within 0.6 points of the whole-match version on every check (Table 9). All on-screen frames is the chosen source, and the first 10 seconds is a streamlined alternative at almost no cost in quality.

### 3.5 Smoothing

Savitzky–Golay windows of 5, 7, 9, and 11 frames were compared, all of degree 2. A degree-3 fit gives the same centre value as degree 2 for the same window, so it smooths identically except near the ends of runs.

**Table 9.** Every variant scored, pooled across Match A and Match B. Zigzag and bone consistency are 99th percentiles of the per-frame values. "Drop and fill" means glitches dropped at k = 3.5 and gaps of up to 2 frames filled linearly. Bone fits use lengths from all on-screen frames unless stated (`general_consistency.parquet`, `engagement_consistency.parquet`, `kicks.parquet`).

<table>
<thead>
<tr><th rowspan="2">variant</th><th colspan="4">limb zigzag (cm)</th><th>angle zigzag (°)</th><th colspan="2">bone consistency (%)</th><th colspan="2">kicks</th></tr>
<tr><th>ordinary</th><th>active</th><th>close</th><th>engagement close</th><th>engagement close</th><th>long limb bones</th><th>foot bones</th><th>passes over 15m/s (% of 1,012)</th><th>shots under 8m/s (of 21)</th></tr>
</thead>
<tbody>
<tr><td>raw</td><td>86.7</td><td>104.5</td><td>151.8</td><td>161.0</td><td>145.0</td><td>32.2</td><td>121</td><td>8.3</td><td>0</td></tr>
<tr><td>smoothing alone, 5 frames</td><td>33.7</td><td>39.8</td><td>57.3</td><td>60.9</td><td>76.8</td><td>30.5</td><td>97</td><td>1.1</td><td>1</td></tr>
<tr><td>smoothing alone, 7 frames</td><td>20.5</td><td>24.0</td><td>33.1</td><td>36.3</td><td>48.5</td><td>29.4</td><td>83</td><td>0.1</td><td>5</td></tr>
<tr><td>smoothing alone, 9 frames</td><td>15.6</td><td>17.1</td><td>23.1</td><td>26.2</td><td>34.5</td><td>29.0</td><td>75</td><td>0.0</td><td>8</td></tr>
<tr><td>smoothing alone, 11 frames</td><td>12.8</td><td>13.5</td><td>17.6</td><td>19.1</td><td>28.1</td><td>29.8</td><td>70</td><td>0.0</td><td>11</td></tr>
<tr><td>5 frames, drop and fill</td><td>33.7</td><td>39.8</td><td>57.0</td><td>60.2</td><td>78.1</td><td>30.5</td><td>98</td><td>1.1</td><td>1</td></tr>
<tr><td>5 frames, drop and fill, fit after smoothing</td><td>34.4</td><td>41.2</td><td>61.1</td><td>68.0</td><td>78.1</td><td>30.5*</td><td>98*</td><td>2.0</td><td>2</td></tr>
<tr><td><b>5 frames, drop and fill, fit before smoothing (chosen)</b></td><td><b>31.3</b></td><td><b>37.3</b></td><td><b>51.0</b></td><td><b>57.1</b></td><td><b>70.6</b></td><td><b>14.8</b></td><td><b>33</b></td><td><b>1.4</b></td><td><b>2</b></td></tr>
<tr><td>5 frames, drop and fill, fit before smoothing, lengths from first 10s</td><td>31.4</td><td>37.4</td><td>51.0</td><td>56.5</td><td>70.6</td><td>15.4</td><td>33</td><td>1.3</td><td>2</td></tr>
<tr><td>7 frames, drop and fill, fit before smoothing</td><td>19.3</td><td>22.6</td><td>29.5</td><td>33.6</td><td>41.4</td><td>16.3</td><td>35</td><td>0.1</td><td>7</td></tr>
<tr><td>9 frames, drop and fill, fit before smoothing</td><td>14.9</td><td>16.3</td><td>20.9</td><td>24.3</td><td>28.8</td><td>18.5</td><td>35</td><td>0.0</td><td>10</td></tr>
</tbody>
</table>

\* Measured before the fit that follows smoothing. After it, every bone is at its usual length.

Longer windows lower jitter, and the shot floor is what stops them. From 5 to 7, 9, and 11 frames, the 99th-percentile close-range zigzag falls from 57 to 33, 23, and 18cm. Each step also puts 3 to 4 more of the 21 shots under 8m/s, and slows the median shot's kicking foot. Without the bone fit, that median falls from 13.3m/s raw to 12.2 (5 frames), 10.2 (7), 8.3 (9), and 7.9 (11). The chosen window is 5 frames, which is the only one of those tested that keeps all but 2 of 21 shots above the floor with the bone fit, and it brings the passes over the ceiling from 8.3% to 1.4%. Figure 2 (`outputs/fig2-jitter-and-speed.png`) shows the trade for every method.

## 4. The chosen settings and what they do to the data

**Table 10.** The chosen clean-up, `WORKING_METHOD` in `goalside v0.2.0`'s `goalside.skillcorner.clean` module.

| Step | Setting |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------- |
| 1. drop collapsed frames | on: frames whose joints all lie within 0.3m |
| 2. drop glitches | joints whose zigzag or jump is more than 3.5 times its body part's normal range (Table 4); error-ratio check off |
| 3. fill gaps | linear, gaps of up to 2 frames, every body part |
| 4. fit bone lengths | before smoothing, to each player's median lengths over all on-screen frames of the match |
| 5. smooth | Savitzky–Golay, window 5 frames (0.2s), degree 2, within each run of present frames |

In code, where its name is `sg5o2-drop-fill-linear-prefit-all`:

```python
from goalside.skillcorner.clean import WORKING_METHOD, BoneSource, CleanMethod

WORKING_METHOD == CleanMethod(window=5, drop_glitches=True, fill=True, fit_bones=True, fit_order="before",
                              bone_source=BoneSource("all"))
```

Cleaning a whole match this way took 93s for Match A's 32 players and 1.54 million player-frames with pose, read one player at a time: 19s reading the `skillcorner.pose` table, 17s measuring the bone lengths, and 57s cleaning, about 2ms per 65-frame player-window. The scripts behind this paper take longer, about 25 minutes in all (Appendix B), because they clean the same frames once for every variant compared and, in the gap test, once for every gap length deleted.

**Table 11a.** Zigzag in raw pose data and after the chosen clean-up, pooled across Match A and Match B. As in Table 1a, each frame has one limb and one angle zigzag value, the largest among its joints or angles, and the table gives the median and 99th percentile of those values over the frames in each row.

<table>
<thead>
<tr><th rowspan="3">frame set</th><th colspan="4">limb zigzag (cm)</th><th colspan="4">angle zigzag (°)</th></tr>
<tr><th colspan="2">raw</th><th colspan="2">chosen clean-up</th><th colspan="2">raw</th><th colspan="2">chosen clean-up</th></tr>
<tr><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th></tr>
</thead>
<tbody>
<tr><td>all</td><td>12.6</td><td>95.4</td><td>7.2</td><td>34.4</td><td>11.7</td><td>95.6</td><td>6.8</td><td>38.6</td></tr>
<tr><td>ordinary</td><td>11.8</td><td>86.7</td><td>6.9</td><td>31.3</td><td>10.9</td><td>87.3</td><td>6.4</td><td>34.7</td></tr>
<tr><td>active</td><td>14.3</td><td>104.5</td><td>7.9</td><td>37.3</td><td>13.6</td><td>104.3</td><td>7.6</td><td>43.0</td></tr>
<tr><td>on the ball</td><td>17.6</td><td>102.4</td><td>9.9</td><td>38.6</td><td>16.0</td><td>98.2</td><td>9.1</td><td>40.6</td></tr>
<tr><td>close</td><td>20.9</td><td>151.8</td><td>10.4</td><td>51.0</td><td>19.9</td><td>147.3</td><td>10.3</td><td>68.8</td></tr>
<tr><td>engagement close</td><td>27.0</td><td>161.0</td><td>14.0</td><td>57.1</td><td>25.3</td><td>145.0</td><td>13.0</td><td>70.6</td></tr>
</tbody>
</table>

**Table 11b.** Bone consistency in raw pose data and after the chosen clean-up: the median and 99th percentile of each frame's worst bone, in %.

<table>
<thead>
<tr><th rowspan="3">frame set</th><th colspan="4">long limb bones off usual length (%)</th><th colspan="4">foot bones off usual length (%)</th></tr>
<tr><th colspan="2">raw</th><th colspan="2">chosen clean-up</th><th colspan="2">raw</th><th colspan="2">chosen clean-up</th></tr>
<tr><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th><th>median</th><th>99th pct</th></tr>
</thead>
<tbody>
<tr><td>all</td><td>6.8</td><td>32.2</td><td>0.6</td><td>14.8</td><td>8.5</td><td>121</td><td>0.9</td><td>33.2</td></tr>
<tr><td>ordinary</td><td>6.6</td><td>27.0</td><td>0.5</td><td>12.0</td><td>8.0</td><td>91.9</td><td>0.9</td><td>29.4</td></tr>
<tr><td>active</td><td>7.3</td><td>34.6</td><td>0.7</td><td>17.4</td><td>9.6</td><td>143</td><td>1.0</td><td>36.4</td></tr>
<tr><td>on the ball</td><td>8.0</td><td>28.0</td><td>0.9</td><td>17.3</td><td>10.6</td><td>95.4</td><td>1.5</td><td>32.1</td></tr>
<tr><td>close</td><td>8.9</td><td>63.7</td><td>1.2</td><td>33.6</td><td>13.3</td><td>399</td><td>1.8</td><td>54.1</td></tr>
<tr><td>engagement close</td><td>10.9</td><td>66.2</td><td>2.0</td><td>36.7</td><td>17.6</td><td>416</td><td>3.1</td><td>59.4</td></tr>
</tbody>
</table>

Figure 7 (`outputs/fig7-chosen-against-raw.png`) shows the 99th-percentile zigzag and the median bone consistency by frame set.

What the clean-up does:

- **It cuts jitter to about half at the median and a third at the 99th percentile.**
- **It leaves bones near their usual lengths.** The fit sets every length, and the smoothing that follows moves them off again slightly: in the median frame the worst long limb bone ends 0.6% from its usual length, and at the 99th percentile 14.8%, or 33.2% for the foot bones.
- **It moves joints by a few centimetres.** The median joint moves 1.6cm (trunk) to 3.2cm (feet and hands) from its raw position over all frames, and 2.2–4.4cm in close frames. At the 99th percentile it moves 8–18cm over all frames and 15–30cm in close frames.
- **It slows kicks by about 1m/s at the median.** Shots' peak foot speed (10th / 50th / 90th percentile) goes from 9.5 / 13.3 / 16.9m/s raw to 8.5 / 12.2 / 13.8. Passes' goes from 6.2 / 9.9 / 14.5 to 5.2 / 8.4 / 12.3.
- **It leaves close-range frames the worst.** Their 99th-percentile limb zigzag, 51cm, is above the raw median of every frame set. Their worst foot bone is 54% off at the 99th percentile.

**Table 12.** The chosen clean-up per match.

| Measure, with raw pose data in brackets | Match A | Match B |
| ---------------------------------------------------- | ------------------ | ------------------ |
| limb zigzag, ordinary, 99th percentile | 30.4cm (83.2) | 32.1cm (89.4) |
| limb zigzag, engagement close, 99th percentile | 57.6cm (169.4) | 55.1cm (158.8) |
| thighs, shins, upper arms, 99th percentile | 14.7% (34.2) | 14.9% (30.3) |
| foot bones, 99th percentile | 33.4% (123.4) | 33.0% (119.8) |
| passes over 15m/s | 1.1% of 535 (8.2%) | 1.7% of 477 (8.4%) |
| shots under 8m/s | 0 of 10 | 2 of 11 |
| shots' median peak foot speed | 12.0m/s (14.0) | 12.2m/s (13.3) |

## 5. Discussion

### 5.1 A bone fit is a useful step before smoothing

Smoothing alone barely changes bone length consistency (30.5% against 32.2% raw at the 99th percentile), because smoothing only averages each joint's position with the frames either side, so a bone that is the wrong length for several frames in a row is still the wrong length after smoothing. Without a fit, bone lengths therefore stay almost as variable as in raw pose data. The fit corrects lengths by construction. Placed before smoothing, it also lowers zigzag, most at close range, because smoothing absorbs its corrections, so the chosen variant improves on both bones and jitter, whereas fitting after smoothing trades one for the other.

### 5.2 Identifying glitches has to allow for genuine fast movement

A glitch is found by how far a joint moves between frames, but real movement can be fast too: a kick's leg moves faster, relative to the hips, than almost anything else a player does. Any threshold low enough to catch moderate errors also catches real kicks: at k = 2, 3 of 21 shots and 49 of 1,012 passes. At 3.5 the step removes only gross errors, which is why close-range frames remain the worst after cleaning. An explanation not tested here is that many close-range errors are of a kind no check on a single player's joints can detect, such as a joint taken from the opponent, which moves like a real joint because it is one.

### 5.3 The smoothing window is limited by how much it slows real kicks, which is measured only roughly

Two of 21 shots under 8m/s at 5 frames could be over-smoothing, or slow placed shots below Kryger et al.'s softest, or shots whose kick the event frame places imprecisely. The choice between 5 and 7 frames does not depend on which. At 7 frames, 7 of 21 shots fall under the floor, a third of them, which is more than any of those explanations would account for.

### 5.4 Bone lengths are a property of the player that a few seconds of pose estimate well

Every source tested, from 10 random seconds to the whole match, lands within about 2% of the whole-match median for most players, and the first 10 seconds on screen changes no check by more than 0.6 points. The median over many frames is robust to the glitches within them, so the frames chosen matter less than having enough of them. The source with the fewest frames, the defenders' ordinary movement before paper 003's engagements at a median of 38 frames each, lands furthest from the whole-match lengths, 2.2% for the median player and 4.6% at the 90th percentile.

### 5.5 Limitations

- **There is no ground truth.** Every check is a proxy, and the settings were chosen by judging the trade-offs between four of them. A different judgement, such as treating shots under the floor as acceptable, would choose a longer window. For the same reason, no dropped joint was checked against the video, so some may be real, extreme movement in a challenge.
- **The pass ceiling and the shot floor are heuristics resting on little evidence.** Both use one study's ball speeds, from one player (Kryger et al., 2019), and a range of ball-to-foot speed ratios from studies of instep kicks (Kellis and Katis, 2007), which may not hold for that player's softest shots. The ratios also depend on which point of the foot is measured, and the paper's foot point, the mean of four joints, will read lower than a toe. A different ratio would move the floor by a metre or two either way, which could change the count of shots under it but would not change the order of the windows. The pass ceiling is a judgement too, and some real passes may exceed it. Both lines are used to compare methods, for which a fixed line serves, not to declare any one kick impossible.
- **It is hard to pick the shots that make a fair test.** Only 21 of 52 footed shots pass the kicking-foot classifier, which leaves out shots struck on the run, where both feet move fast, so the shots tested are the cleaner and more stationary kicks. The classifier can also keep a shot whose speed signal comes from a noise spike rather than the kick.
- **Errors at close range are reduced but not removed.** The glitch threshold that spares the shots drops only 0.11% of joints in close frames, so most of the large movements found there stay in the data, and smoothing spreads each one over a few frames instead of removing it. Close frames therefore still have a 99th-percentile limb zigzag of 51cm after cleaning, against 31cm in ordinary frames.
- **The sample only covers outfield players in open play in two matches.** Goalkeepers and set pieces are left out, and players on the ground or at the edge of the camera's view are rare in it, so movement such as a goalkeeper's dive or a sliding tackle is not in the normal range and could be dropped as a glitch. The normal range and the active thresholds are also percentiles of these two matches' broadcasts, and would shift with another competition's camera and production.
- **Ordinary movement is identified before anything has been cleaned.** Judging a clean-up needs frames known to hold ordinary movement, but identifying them needs movement data that is already clean. The labels here come from tracking, which is separate from pose so pose errors cannot set them, but tracking is not cleaned either, and acceleration and turn rate, as differences of positions, amplify its errors: the largest accelerations in the tracking, up to 34m/s², are beyond what players do. Noise raises a frame's measured acceleration more often than it lowers it, so it would tend to move ordinary frames into the active set rather than the reverse. That was not checked against the video.

## 6. Implications

- **A streaming pipeline could fit bones from the first 10 seconds on screen.** It would clean pose as it is read, at a cost of under a point on every check.

## Future points for research

- **Clean-up settings for close engagements.** The chosen settings leave the most error in frames where players are within 1m of each other, which are the frames a tackle or a challenge is measured in. Settings aimed at those frames alone, such as a lower glitch multiple, could be investigated, along with a quality flag for each measure taken there.
- **Firmer kick thresholds.** The pass ceiling and the shot floor were taken as quick thresholds from a small amount of literature, and a firmer basis for both would make the kick checks more reliable.
- **Other smoothing methods.** Other filters, such as a Butterworth filter, which removes movement above a chosen frequency, could be compared on the same checks through `CleanMethod`.
- **Extend the samples** to goalkeepers, set pieces, and players on the ground, each as its own frame set. Goalkeepers in particular would need their own normal range, since their movement is not in the sample.

## Sources

- SkillCorner, [body pose README](https://github.com/SkillCorner/opendata/blob/master/data/bodypose/README.md): tracking and pose are "generated separately", and the per-joint error "is defined so that 90% of estimated key points are sitting within this error radius".
- Kryger, K. O., Mitchell, S. and Forrester, S. (2019). Assessment of the accuracy of different systems for measuring football velocity and spin rate in the field. _Proceedings of the Institution of Mechanical Engineers, Part P: Journal of Sports Engineering and Technology_ 233(2), 324–330, [record and abstract](https://lida.sport-iat.de/dfb/Record/4055630?lng=en): one skilled male player "performed 70 shots covering a wide range of ball velocities (12-30 m·s-1)".
- Kellis, E. and Katis, A. (2007). Biomechanical characteristics and determinants of instep soccer kick. _Journal of Sports Science and Medicine_ 6(2), 154–165, [on PubMed Central](https://pmc.ncbi.nlm.nih.gov/articles/PMC3786235/): "For instep kicks, ball-to-foot speed ratios reported in the literature range from 1.06 to 1.65".
- ['Do my legs look long in this?': Identifying and addressing inconsistencies in SkillCorner open body pose data](../003-engagement-pose-checks/pose-checks-and-smoothing-on-engagements-ai.md), blog-paper 003, for the engagement close frames and the error-radius finding.
- SkillCorner's open body pose data, Dynamic Events data, phases of play, tracking and match information for matches 1925299 and 1996435, converted with `goalside v0.2.0` into the tables listed in section 2.3. Any figure or table taken from this paper carries the credit "Data: SkillCorner open data (https://github.com/SkillCorner/opendata)".

## Appendices

### Appendix A: versions

The paper's results come from `goalside v0.2.0`, reading these tables at these schema versions:

| Table | Schema version |
| --- | --- |
| `skillcorner.pose` | 1 |
| `skillcorner.pose_frames` | 1 |
| `skillcorner.tracking` | 1 |
| `skillcorner.dynamic_events` | 1 |
| `skillcorner.phases_of_play` | 1 |
| `skillcorner.match_players` | 1 |

It cleans pose with `goalside v0.2.0`'s `goalside.skillcorner.clean` module, which adds no tables or schema versions to `v0.1.0`'s.

`goalside v0.2.0` converted them from this data:

| Data | Version | Checked |
| --- | --- | --- |
| SkillCorner open data | [`opendata` commit 4340d27](https://github.com/SkillCorner/opendata/tree/4340d274572876239c154c90bc507a9b3250a656) (2026-09-14) | The Dynamic Events and phases of play CSVs and `match.json` match the commit by git hash, and the tracking files by their Git LFS SHA256 |
| Full body pose | SkillCorner's [opendata-bodypose](https://huggingface.co/datasets/SkillCorner/opendata-bodypose) dataset on Hugging Face | Each archive matches the size and SHA256 in `data/bodypose/MANIFEST.json` at the same commit, which `goalside` checks when it downloads it |

`goalside` downloads SkillCorner's files from the `opendata` repository's `master` branch. Reproducing the paper after a later SkillCorner commit would mean taking the files from commit 4340d27, for example from a clone of `opendata` at that commit, and passing each to `goalside`'s converter functions as `source`.

### Appendix B: the analysis scripts

The analysis runs as six scripts in this folder, in the order below, with two modules beside them:

- `samples.py` reads the samples from `goalside`'s tables: the general sample and its tracking labels, the footed passes and shots with the kicker's pose around each and the kicking-foot classifier, and the defenders' engagement windows from paper 003's first stage.
- `comparison.py` holds the measures (limb and angle zigzag, bones against their usual length, how far each body part moved, peak foot speed), the grid of `CleanMethod` variants and a table of their settings, the normal-range table, and the comparison tables, each one row per method, frame set, measure and statistic.

Every script needs both matches' tables in `goalside`'s data directory (the `goalside.data_dir()` function), loaded as the README describes, and writes to `outputs/` in this folder. Paper 003's first stage (`papers/003-engagement-pose-checks/engagement-windows.py`) has to be run before B.3, B.4 and B.6, which read its `outputs/`. The clean-up itself is `goalside.skillcorner.clean`: every script cleans pose with its `clean_pose` function and a `CleanMethod`.

#### B.1 The general sample

**Location.** `general-sample.py` in this folder. The results above come from `goalside v0.2.0`.

**How to run it.**

```
uv run python papers/005-pose-clean-up/general-sample.py
```

It takes about a minute and a half.

**Structure.**

```
main
  for each match:
    samples.sample_windows(match, 200, seed=0)          # windows wholly in open play
    samples.window_poses(windows)                       # each outfield player's pose per window
    with_movement(detected tracking) -> nearest_player  # speed, acceleration, turn rate, nearest_m
  active thresholds = 80th percentiles over the sample's player-frames
  samples.movement_labels(items, motion, thresholds)    # masks per window
  samples.save_sample(...)                              # general_sample.npz / .parquet
  counts by match -> general_sample.json                # Table 3
```

**Steps.**

```
open frames   = tracking frames in phases_of_play where team_in_possession_phase_type != set_play,
                matched on (period, frame)
candidates    = every start frame in a run of consecutive open frames with 30 frames (3s) after it
windows       = 200 non-overlapping draws, rng seeded with [0, match_id]
                -> pose_first = pose_frame(start), pose_last = pose_first + 74
pose          = skillcorner.pose filtered to (match_id, period, frame in window), player not a goalkeeper
                (skillcorner.match_players player_role_acronym == "GK"), one PlayerPose per player per window
motion        = goalside's with_movement(tracking rows where is_detected):
                speed, acceleration, turn_rate (null below 1m/s), taken as |turn_rate| in °/s;
                nearest_m = min distance to another detected player, same frame
labels        = join on (match_id, period, player_id, tracking frame = tracking_frame(pose frame) = (2 × pose frame) // 5):
                active   = |acceleration| > 1.30 or |turn_rate| > 34.9
                ordinary = acceleration known and not active
                on_ball  = possession_player_id (skillcorner.pose_frames) == player_id
                close    = nearest_m < 1
```

**Outputs.**

- `general_sample.npz`: `points` (frames × 29 × 3, float32), `error` (frames × 29), and the masks `ordinary`, `active`, `on_ball`, and `close`, concatenated over player-windows.
- `general_sample.parquet`: one row per player-window (`window`, `match_id`, `period`, `player_id`, `first_frame`, `rows`).
- `general_sample.json`: the thresholds and the counts in Table 3.

#### B.2 The shot selection

**Location.** `shot-selection.py` in this folder.

**How to run it.**

```
uv run python papers/005-pose-clean-up/shot-selection.py
```

It takes under a minute.

**Steps.**

```
shots   = dynamic_events in Matches A and B where event_type == player_possession, end_type == shot,
          not is_header; frame = pose_frame(frame_end)
windows = the shooter's pose at frame + (-15 .. 15), read per (match_id, period)
classify_kicking_foot(windows, at = 15):
    foot  = mean of ankle, heel, big toe, small toe
    speed = mean horizontal speed over at-2 .. at+2; kicking foot >= 2 × the other   (speed signal)
    travel: in the facing frame at `at`, the kicking foot goes further forward at-3 .. at+1
    kick_foot = the foot both signals pick, else null; null if any frame at-3 .. at+2 is incomplete
```

**Outputs.** `shot_selection.parquet`: one row per footed shot with both feet's speeds and travel, each signal's verdict, and `kick_foot`.

#### B.3 The normal range and the multiple k

**Location.** `glitch-thresholds.py` in this folder.

**How to run it.**

```
uv run python papers/005-pose-clean-up/glitch-thresholds.py
```

It needs B.1's output and paper 003's first stage, and takes about a minute. It fails if `goalside`'s `NORMAL_RANGE` differs from the measured range by more than its rounding, so the package's defaults cannot drift from this paper.

**Structure.**

```
main
  load_sample(general_sample.npz)
  samples.kick_windows(pass_table()) ; kick_windows(shot_table())     # Kick(pose, side, at)
  comparison.glitch_threshold_table(general + pass windows, on-screen masks) -> normal_range.json   # Table 4
  for k in 1, 1.5, 2, 3, 3.5, 4: kicks flagged; joints flagged per frame set -> glitch_k.parquet   # Table 5
  drift check against goalside's NORMAL_RANGE
```

**Steps.**

```
per player (match_id, player_id): usual error = median p90_mae_cm per joint over on-screen frames
glitch_measures(points, error, usual error):                 # goalside.skillcorner.clean
    relative = points - points[:, midHip]
    zigzag[t] = |relative[t+1] - 2 relative[t] + relative[t-1]|   (m)
    jump[t]   = |relative[t] - relative[t-1]| × 25                (m/s)
    error_ratio = error / usual error
normal range[check, part] = 99th percentile over on-screen frames' joints in that body part
flagged at k = zigzag > k × range or jump > k × range   (per joint's body part; NaN never flags)
kick flagged = any flagged joint among the kicking foot's ankle, heel, toes and the kicking knee,
               frames at-3 .. at+3
joints flagged in a set = flagged & present / present, over the set's frames
```

**Outputs.** `normal_range.json`: `{check: {body part: value}}`. `glitch_k.parquet`: one row per k, with the columns of Table 5.

#### B.4 The bone lengths

**Location.** `bone-lengths.py` in this folder.

**How to run it.**

```
uv run python papers/005-pose-clean-up/bone-lengths.py
```

It needs paper 003's first stage, for the ordinary-movement source, and takes about 8 minutes.

**Steps.**

```
for each match, for each player, read one player at a time:
    poses  = goalside's player_poses(skillcorner.pose rows for the player)
    speed  = with_movement's speed (detected rows) at the tracking frame each pose frame falls in, tracking_frame(pose frame)
             (detected positions either side)
    marks  = speed0-1, speed0-2, speed2-4: speed in [low, high);  ordinary: the defender's 25 frames
             before the physical start of each of paper 003's engagements with pose
    for each source (all, first10s, random10s seeds 0-4, the three speed bands, ordinary):
        frames = goalside's select_bone_frames(source, poses, marks)   # on-screen frames only
        usual  = median of each bone's length over the frames; spread = IQR / median
```

**Outputs.** `bone_lengths.parquet`: one row per match, player, source, and bone. `bone_sources.parquet`: one row per player and source, with `frames`, `spread`, `vs_reference`, and `left_right`.

#### B.5 The gap limits

**Location.** `gap-limits.py` in this folder.

**How to run it.**

```
uv run python papers/005-pose-clean-up/gap-limits.py
```

It needs B.1's and B.4's outputs. It takes about 7 minutes and writes to `outputs/gap_limits/`.

**Structure.**

```
main
  load_sample; usual error per player
  stretches: runs of >= 21 frames, on-screen with no glitch at GlitchThresholds() defaults,
             typed by the label at the centre frame; 1,500 drawn per type, rng seed 0
  for ordinary, active:
    comparison.gap_fill_table(poses, stretches, gaps 1..8, linear and cubic, METHOD, lengths)
    comparison.noise_floor_table(poses, stretch masks, METHOD, lengths)
    gap_limits(fill, floor)                                   # Table 6 and the limits
  gap_limits.json, gap-limits.png (Figure 4)
```

**Steps.**

```
METHOD = CleanMethod(window=5, fit_bones=True, fit_order="before", bone_source=BoneSource("all"))
for each stretch, gap length g, kind:
    delete g frames (all joints) from the stretch's middle
    clean the stretch ± 10 frames with METHOD, fill on, max_gap = g
    fill error = |filled joint − METHOD output on the intact stretch|   (cm, per body part)
jitter line = |raw joint − METHOD output| on the stretches' frames      (cm, per body part)
limit[part] = longest g from 1 with p90 fill error <= p90 jitter for every gap up to it
```

**Outputs.** `gap_fill_<type>.parquet` and `noise_floor_<type>.parquet`, both in the long layout of the comparison tables (`method`, `set`, `measure`, `statistic`, `value`), where `method` is the fill kind and `set` the gap length. `gap_limits.json`: the stretch counts and limits per type and kind, and the method.

#### B.6 The variants, the checks, and the figures

**Location.** `variants.py` in this folder.

**How to run it.**

```
uv run python papers/005-pose-clean-up/variants.py
uv run python papers/005-pose-clean-up/variants.py --figures-only
```

It needs B.1, B.3 and B.4 run first, and paper 003's first stage. It takes about 6.5 minutes, 6 of them on the general sample. The second form redraws the figures from the saved tables.

**Structure.**

```
run
  method_table(METHODS) -> methods.parquet
  consistency_table(METHODS, general sample, sets "<match>|<label>" and "pooled|<label>")
                                            # general_consistency.parquet  (Tables 1a, 1b, 7, 9, 11a, 11b, 12)
  consistency_table(METHODS, engagement windows with a close set)
                                            # engagement_consistency.parquet
  kick_speed_table(METHODS, passes, ceiling 15) ; kick_speed_table(METHODS, shots, floor 8),
      pooled and per match                  # kicks.parquet
figures                                     # fig1, fig2, fig3, fig5, fig6, fig7
```

**Steps.**

```
METHODS = method_grid(window=[None, 5, 7, 9, 11])                 # raw and smoothing alone
        + sg5 drop-fill; sg5 drop-fill fit-after all; sg5 drop-fill prefit all (WORKING_METHOD);
          sg5 drop-fill prefit first10s; sg7 and sg9 drop-fill prefit all
consistency_table, per method and window:
    cleaned = clean_pose(pose, method, lengths for the method's source)
    limb_zigzag, angle_zigzag on cleaned
    bone_off per bone set against the all-frames lengths, on cleaned
        (for a fit after smoothing: on the same method with that fit off)
    moved_cm per body part = median |cleaned − raw| over the part's joints
    status shares (raw, dropped, filled, smoothed)
    -> p50, p90, p99 and n per frame set
kick_speed_table, per method and kick:
    peak = max horizontal speed of the cleaned foot point over at-3 .. at+3
    share above the ceiling, share below the floor; p10, p50, p90
```

**Outputs.**

- the three consistency and kick tables, in the long layout (`method`, `set`, `measure`, `statistic`, `value`), with `set` as `<match>|<label>` or `pooled|<label>`;
- `methods.parquet`: every setting of every method, one row each. Each method is stored under a name that lists its settings: `sg5o2` is Savitzky–Golay smoothing over 5 frames at order 2, `drop-fill-linear` is glitch dropping with linear filling, `prefit-all` and `fit-all` are a bone fit before and after smoothing to lengths from all on-screen frames, and `first10s` takes the lengths from the first 10 seconds on screen instead;
- the figures, numbered as in the text. Figure 4 is drawn by B.5.

**Reuse.** Comparing a new variant means adding a `CleanMethod` to `METHODS` and rerunning; the comparison tables take any method.

## Revisions

**2026-11-29.** The analysis scripts now pair each pose frame with the tracking frame it falls in, using `goalside`'s `tracking_frame` function, where they had paired it with the nearest tracking frame through a function of their own. A pose frame takes its movement labels, its close flag, and its tracking speed from that tracking frame, so the change moves 17,508 of the general sample's 420,179 labelled frames between ordinary and active movement, labels or unlabels 1,683 more, moves 958 into or out of the close set, and moves some frames between the speed bands of Table 8. Every number that depends on those labels was recomputed:

- the counts of ordinary, active, and close frames (Tables 1a, 1b, and 3), and the figures measured on those frames in Tables 1a, 1b, 5, 9, 11a, 11b, and 12, which move by at most 0.6cm, 0.6°, or 0.6 percentage points;
- the close-range zigzag in Tables 7 and 9 and the text, where the chosen clean-up's 99th percentile goes from 51.6 to 51.0cm (52 to 51cm in the text);
- Table 8's 0–1m/s speed band, whose median difference goes from 2.1% to 2.2%;
- Table 6 and the gap limits that follow it. The limits for a linear fill change by one frame for the head and the trunk: the stretches are typed by the label at their centre frame, so a different 1,500 are drawn for each movement type, and the fill errors that decide those limits sit close to the jitter line. The chosen limit of 2 frames for every body part is unchanged.

The normal range (Table 4), the glitch thresholds, the shot selection, the kick results, the active thresholds as printed (1.29m/s² and 34.4°/s), the whole-sample and on-the-ball figures, and every chosen setting are unchanged.

**2026-12-01.** The analysis scripts now take tracking speed, acceleration, and turn rate from `goalside`'s `with_movement` function, given detected positions only, where they had computed them through functions of their own. Speed is the same on every frame. Acceleration had been the change in speed between the frames either side, and turn rate the change in heading between them with both above 1m/s; `with_movement` takes both from the second difference over two frames either side, and needs 1m/s only at the frame itself. The two versions of acceleration differ by a median of 0.005m/s² over both matches' detected tracking. Every number that depends on them was recomputed:

- the active thresholds, from 1.29 to 1.30m/s² and from 34.4 to 34.9°/s;
- the counts of ordinary and active frames (Tables 1a and 3), which move by at most 151 per match, and the clean stretches, and the ordinary and active figures in Tables 1a, 9, 11a, 11b, and 12, which move by at most 0.2 in the last digit shown;
- Table 6 and the gap limits, where the head's limits for a linear fill return to those first published, 2 frames in ordinary movement and 3 in active;
- the largest acceleration in the tracking, from 24 to 34m/s², in the definitions and the limitations.

Section 3.3 also says that the head's and the trunk's limits move by a frame when the sample changes slightly. The close and on-the-ball sets, the bone sources in Table 8 as printed, the normal range, the glitch thresholds, the kick results, and every chosen setting are unchanged.
