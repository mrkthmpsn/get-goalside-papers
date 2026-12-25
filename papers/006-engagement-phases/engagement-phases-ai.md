---
goalside: 0.4.0
history:
- date: 2026-11-29
  event: published
- date: 2026-11-29
  event: revised
- date: 2026-12-25
  event: revised
---

# 'Crouch, pause, engage': splitting defensive encounters with ball-carriers into phases

**Why study this?:** I wanted to investigate something around tackling with body pose data, struggled, and then had an idea that seemed interesting.

---

## Abstract

This blog-paper creates a method of splitting a defender's on-ball engagement with a ball-carrier into three phases, using SkillCorner's body pose, tracking, and Dynamic Events data. The three phases are:

1. the 'approach', while the defender closes in;
2. the 'hold', a period when the two players are in close proximity;
3. the 'challenge', while the defender's leg actively challenges towards the ball.

We then divide these phases into categories: approaches and challenges by direction, and holds by duration. 

The rules are applied to all 1,961 of SkillCorner's on-ball engagements in two A-League matches, Match A (Brisbane Roar v Perth Glory, ID 1925299, 2024-12-21) and Match B (Sydney FC v Adelaide United, ID 1996435, 2025-02-01). They find 546 qualifying 'encounters' (where players are in close proximity, the engagement is not an aerial or bouncing ball, etc). 145 of those encounters have a challenge.

For further analysis, defensive position groups are separated into central defenders and full-backs, to be compared with each other and with other non-defender players.

The findings:

- **The most common 'approach' type is drawing alongside (side-by-side) an opponent**: this held across position groups, 32% of centre-backs' encounters, 48% of full-backs', and 31% of everyone else's.
- **Centre-backs engage least often**, one encounter every 13.4 minutes played, against 7.8 for full-backs and 6.2 for everyone else.
- **Most challenges come almost as soon as the players are close.** The defender's leg goes in within 0.2s of the two players coming within 2m of each other in 91 of the 145 challenges (63%).
- **Almost no statistically significant differences between the position groups in how they approach, hold, or challenge in this sample**. Granted, this is not hugely surprising in a sample of just two matches.

Part of the motivation for dividing the data around encounters in this way is that (with a larger sample size of data) this may inform guidance on training splits for players in different positions.

## 1. Introduction

Body pose data gives the positions of a player's joints at 25 frames per second, so it can show how players move as well as where they are. 

The work behind this blog-paper began by using it to look at defenders at a single moment, the frame of a challenge against a ball-carrying player. Defenders' poses in 453 on-ball engagements were grouped by how similar they were, and no distinctive groups came out of it, apart from a split by how far the defender was turned towards the player with the ball (Appendix D).

That was disappointing, and forced a different approach.

This blog-paper therefore works with the few seconds leading up to a challenge, and splits them into phases. The phases are intended as a building block so that later work can build on, potentially analysing commonalities of (un)successful encounter phases.

The blog-paper asks three questions:

1. How can a defender's encounter be split into phases, and how long does each phase last?
2. How can these phases be divided into categories?
3. Do centre-backs, full-backs, and other players differ in the situations they defend in?

The pose data is cleaned using the method chosen in [Body horror: Finding thresholds and order for the adjustment of SkillCorner open body pose data](../005-pose-clean-up/pose-clean-up-ai.md).

## 2. Definitions

**On-ball engagement.** A record in SkillCorner's Dynamic Events data of `event_type` `on_ball_engagement`, of one player defending against the player with the ball. There are 1,961 across the two matches.

**Defender and carrier.** The two players in an on-ball engagement. The **defender** is the engaging player, whatever position they play in, and the **carrier** is the player with the ball.

**Encounter.** One meeting of the defender and the carrier at close range within an on-ball engagement, from the defender's approach up to either they make a challenge or to the end of the carrier's possession (if no challenge or if the ball-carrier passes the ball before one can be made). This is the unit that the blog-paper splits into phases (section 3.2). An on-ball engagement can contain no encounter, one, or multiple.

**Carrier's possession.** The spell on the ball that the on-ball engagement belongs to. Each on-ball engagement names a player possession, a Dynamic Events record of one player's spell on the ball, and the possession runs between that record's start and end frames.

**Distance between the players.** The distance on the horizontal plane between the two players' hips (the `midHip` joint), in metres. Where either player has no pose data, it is the distance between their tracking positions, as long as the camera detected both.

**Leg distance.** The distance from the defender's nearest leg point (knees, ankles, heels, and toes) to the carrier's nearest foot point (ankles, heels, and toes), in metres.

**Running direction.** The direction in which a player's hips are moving across the pitch, averaged over 9 pose frames (0.36s). A player moving at under 1m/s has no running direction.

**Position group.** The defender's position in the Dynamic Events data, grouped into centre-backs (LCB and RCB), full-backs (LB and RB), and everyone else. No goalkeeper has an encounter.

**Minutes per encounter.** A position group's total minutes played, divided by its number of encounters. Four centre-backs who each play 90 minutes contribute 360 minutes.

**Percentiles.** The nth percentile is the value below which n% of the measurements lie, and the median is the 50th.

**Fisher's exact test.** A test of whether a share differs between two groups, which suits small counts. Its p-value is the probability of a difference at least as uneven as the one measured, if the share were really the same in both groups. A p-value of 0.05 is one chance in 20.

**Benjamini–Hochberg correction.** An adjustment of p-values for running many tests at once, since among 63 tests a few would fall below 0.05 by chance alone. A difference counts as confirmed when its adjusted p-value is below 0.05, which keeps the expected share of chance findings among the confirmed differences below one in 20.

## 3. Splitting an encounter into phases

This section summarises what the analysis code does; Appendix B describes the code itself.

### 3.1 Data

The data is SkillCorner's open data for Match A and Match B: body pose and ball location data at 25 frames per second, player tracking data at 10 frames per second, the Dynamic Events data, and each match's line-ups and minutes played.

Each on-ball engagement was studied over a window running from five seconds before SkillCorner's record of it starting to two seconds after the record ends. Both players' pose data in that window was cleaned with `goalside v0.2.0`'s `WORKING_METHOD`, the method chosen in the [pose clean-up blog-paper](../005-pose-clean-up/pose-clean-up-ai.md), which removes glitches, fits each player's bone lengths, and smooths.

### 3.2 The three phases

Figure 1 shows one encounter split into its phases. The carrier already has the ball when the approach starts, with the two players 4.5m apart, and they close to 2m over 1.6s. The defender holds within 2m for 0.3s, and then the defender's leg goes in, coming to 0.04m from the carrier's feet, in a challenge that lasts for 1.5s.

The rules measure the defender's leg against the carrier's feet rather than against the ball. The [event moments blog-paper](../004-event-moments/event-moments-ai.md) found that the ball and the pose data don't line up closely in these matches: at its closest to the ball around the start or end of a player's possession, the player's nearest pose foot is a median of 0.6m away, and within 0.25m in fewer than a quarter of possessions. A rule on the leg's distance to the ball would need thresholds as large as that gap.

![One encounter split into its phases](figures/fig1-phases.png)

**Figure 1.** One encounter (Match B, `9_815`). The shaded areas are the phases, and the dotted lines are the distances that the rules use.

The rules that set each phase are:

- **The approach is the run-up to the hold.** It covers the time, immediately before the hold, in which the gap between the players was closing at more than 0.3m/s and the ball was within 5m of the carrier. That last designation is so that the approach can be judged to start just prior to a ball-carrier receiving the ball.
- **The hold starts when the two players come within 2m of each other** while the carrier has the ball, or while a teammate's pass to the carrier is on its way, and the ball is within 2.5m of the carrier. The ball is within 2.5m of the player in 97% of the frames in which a player has it, and a median of 1.0m from their hips (Appendix C.2). The hold lasts until a challenge starts, or until the carrier's possession ends when there isn't a challenge. Because the approach runs up to the hold, it always ends with the ball within 2.5m of the carrier.
- **The challenge is the defender's leg going in.** The leg distance has to fall from over 1m to within 0.35m, with the leg within 1.2m of the ball at some point during it. It ends when the leg distance is next over 1m, and no later than 0.3s after the carrier's possession ends. If this happens more than once, the last is used. The leg only has to come within 1.2m of the ball, rather than reach it, because of the gap between the ball and the pose data.

The encounter ends with the challenge, or when the carrier's possession ends if a challenge isn't actually made. Where the two players come together, separate, and come together again in the same possession, each meeting is treated as an encounter of its own, which happened in 12 of the 600 on-ball engagements with any encounter (2.0%).

SkillCorner's on-ball engagement is a record of one player defending against the player with the ball, and can start while the two are still far apart. An encounter is the part of it in which the defender closes in and contests the ball, which is why one on-ball engagement can give two encounters, or (most often) none.

### 3.3 The on-ball engagements with an encounter

SkillCorner's on-ball engagements include defenders who put the carrier under pressure from further away, so most of them have no encounter. Table 1 gives the number of encounters, and the reasons that the other on-ball engagements have none.

**Table 1.** Every on-ball engagement, by whether it has an encounter. Percentages are of each match's total.

<table>
<thead>
<tr><th rowspan="2">result</th><th colspan="2">Match A</th><th colspan="2">Match B</th></tr>
<tr><th>on-ball engagements</th><th>%</th><th>on-ball engagements</th><th>%</th></tr>
</thead>
<tbody>
<tr><td>the players are never within 2m of each other</td><td>373</td><td>39.6</td><td>431</td><td>41.8</td></tr>
<tr><td>they are within 2m, but not while the carrier has the ball or a teammate's pass to them is on its way, with the ball within 2.5m of the carrier</td><td>276</td><td>29.3</td><td>281</td><td>27.3</td></tr>
<tr><td>the defender had the ball in the moments before the 'ball carrier', negating the idea of an 'approach'</td><td>18</td><td>1.9</td><td>16</td><td>1.6</td></tr>
<tr><td>the ball is in the air (over 1.2m high) when the defender's leg is closest to the carrier's feet</td><td>12</td><td>1.3</td><td>12</td><td>1.2</td></tr>
<tr><td>one of several meetings in the same possession, but with no challenge</td><td>5</td><td>0.5</td><td>3</td><td>0.3</td></tr>
<tr><td>an 'encounter'</td><td>259</td><td>27.5</td><td>287</td><td>27.9</td></tr>
<tr><td>total</td><td>943</td><td></td><td>1,030</td><td></td></tr>
</tbody>
</table>

The totals add up to 1,973 rather than the 1,961 on-ball engagements, because the 12 on-ball engagements with two meetings are counted once for each meeting. The ball's height is checked at the moment the defender's leg is closest to the carrier's feet because that is when a challenge would meet the ball, and a ball over 1.2m high then is being contested in the air rather than with a leg on the ground. Of the 546 encounters, 145 have a challenge, 71 in Match A and 74 in Match B.

### 3.4 How the rules were developed

The rules were developed from analysing 29 encounters, in which the author marked where each phase started and ended, and subsequently reviewing further challenges that each draft of the rules found. Appendix C gives an overview of the rules, the main alternatives that were considered, and how much the number of challenges changes when each distance in the challenge rule is moved by 0.1m.

### 3.5 How long the phases last

An approach lasts for a median of 1.36s and a challenge for 0.88s, but the hold before a challenge has a median of only 0.16s, or four pose frames (Table 2). In most challenges, then, the defender's leg starts to go in almost as soon as the two players are within 2m of each other. Only 10 of the 145 holds before a challenge (6.9%) last one second or more, compared to 180 of the 401 that aren't followed by one (44.9%).

**Table 2.** The length of each phase, pooled across both matches.

| phase | encounters | 10th percentile (s) | median (s) | 90th percentile (s) |
| --- | --- | --- | --- | --- |
| approach | 506 | 0.30 | 1.36 | 3.22 |
| hold, when a challenge follows | 145 | 0.04 | 0.16 | 0.64 |
| hold, when no challenge follows | 401 | 0.12 | 0.84 | 2.92 |
| challenge | 145 | 0.42 | 0.88 | 1.92 |

The carrier already has the ball when the approach begins (as in Figure 1) in 100 of the 506 approaches (20%), and receives it during the approach in 369 (73%). In the other 37 (7%), a teammate's pass has come within 2.5m of the carrier but hasn't yet been received when the hold starts, so the carrier receives the ball during the hold.

The other 40 encounters have no approach. In 29 of them, the defender wasn't closing on the carrier at more than 0.3m/s just before the hold started, in 10 the position of the ball or of one of the players is missing just before the hold, so the approach can't be measured, and in 1 the ball was still more than 5m from the carrier. Four of the 40 have a challenge.

## 4. The categories of each phase

### 4.1 Approaches, by direction

An approach is categorised using two angles, each taken as its median over the approach, or over its last 3s when it lasts longer:

- where the defender is, as the angle between the carrier's running direction and the line from the carrier to the defender;
- how the two are running, as the angle between their running directions.

Each angle is divided into three bands:

- where the defender is: in front of the carrier under 30°, beside them from 30° to 120°, and behind them at 120° or more;
- how the two are running: the same way under 60°, across each other from 60° to 120°, and towards each other at 120° or more.

The band in front of the carrier is narrower than the band behind because of what the carrier can see.

The two sets of bands give nine combinations, which are reduced to the six categories in Figure 2. Every approach from behind the carrier is one category, 'chasing from behind', whichever way the defender runs. From beside the carrier, a defender running the same way is 'alongside', and one running across or towards the carrier is 'cutting across from the side'. From in front, each of the three directions is a category of its own: 'backing off in front', 'stepping in from the front', and 'head-on'.

An encounter with no approach, or where either player is moving too slowly to have a running direction, has no approach category. The last 3s is used for categorisation of longer approaches. That applies to 64 of the 506 approaches and changes the category of 6 (Appendix C.2).

![Drawing of the six approach categories](figures/fig2-approach-categories.png)

**Figure 2.** The six approach categories. The name in quotation marks is the short label used in the tables.

![A typical approach in each category](figures/fig3-approach-examples.png)

**Figure 3.** A typical approach in each category. Each is the encounter whose two angles are closest to the category's medians, out of approaches of 1 to 2.5s whose first and last thirds are in the same category and whose players both have pose data. The arrowheads show the direction of movement.

In the most common kind of approach, the defender is beside the carrier and the two are running the same way. This accounts for 34% of encounters, and defenders coming from behind account for another 24% (Table 3). The defender is in front of the carrier in 44 encounters (8%), across the three categories of that kind.

**Table 3.** Encounters by approach category. Match percentages are of that match's encounters. The last column is the percentage of each row's encounters that have a challenge.

<table>
<thead>
<tr><th rowspan="2">approach</th><th colspan="2">both matches</th><th colspan="2">share of encounters by match</th><th rowspan="2">followed by a challenge (%)</th></tr>
<tr><th>encounters</th><th>share of all 546 (%)</th><th>Match A (%)</th><th>Match B (%)</th></tr>
</thead>
<tbody>
<tr><td>'chasing from behind': the defender is behind the carrier</td><td>131</td><td>24.0</td><td>22.8</td><td>25.1</td><td>26.0</td></tr>
<tr><td>'alongside': beside the carrier, both running the same way</td><td>188</td><td>34.4</td><td>36.7</td><td>32.4</td><td>28.2</td></tr>
<tr><td>'cutting across from the side': beside the carrier, running across or towards them</td><td>132</td><td>24.2</td><td>25.5</td><td>23.0</td><td>28.8</td></tr>
<tr><td>'backing off in front': in front of the carrier, both moving the same way</td><td>7</td><td>1.3</td><td>0.8</td><td>1.7</td><td>28.6</td></tr>
<tr><td>'stepping in from the front': in front of the carrier, moving across their path</td><td>16</td><td>2.9</td><td>2.7</td><td>3.1</td><td>37.5</td></tr>
<tr><td>'head-on': in front of the carrier, the two running at each other</td><td>21</td><td>3.8</td><td>3.9</td><td>3.8</td><td>33.3</td></tr>
<tr><td>no approach</td><td>40</td><td>7.3</td><td>5.8</td><td>8.7</td><td>10.0</td></tr>
<tr><td>no category: either player too slow</td><td>11</td><td>2.0</td><td>1.9</td><td>2.1</td><td>9.1</td></tr>
</tbody>
</table>

The kind of approach makes little difference to whether a challenge follows, when all positions are taken together. In each of the six categories, between 26% and 38% of encounters have a challenge. Encounters with no approach have one less often, in 4 of 40 (10%).

The category also describes the approach (or its last 3s) as a whole, from its median angles, rather than where it ends. Approaches seem to look more similar as the defender approaches the carrier: in 188 of the 447 approaches whose first and last thirds of that span can both be categorised (42%), the two thirds fall in different categories, with the most common changes being last third of defender movement fitting into the 'alongside' category. The most common change would be a defender who starts behind the carrier and finishes alongside them (34 approaches), followed by one who starts cutting across from the side and finishes alongside (28).

### 4.2 Holds, by duration

A hold is categorised by how long it lasts: 'straight in' for under 0.2s, 'short' from 0.2s to 1s, and 'long' for one second or more. The gap between the two players keeps closing through almost all holds, so there is little about the movement itself to divide them by.

Of the 145 encounters with a challenge, 91 have a hold of under 0.2s, and only 10 have a hold of one second or more (Table 4). The two columns of the table measure different things. When there is a challenge, the hold is the time between coming within 2m and the leg going in, whereas without a challenge it carries on until the carrier's possession ends, so it tends to be longer.

**Table 4.** Encounters by hold category, pooled across both matches. Percentages are of each column's encounters.

<table>
<thead>
<tr><th rowspan="2">hold</th><th colspan="2">encounters with a challenge</th><th colspan="2">encounters without a challenge</th></tr>
<tr><th>encounters</th><th>%</th><th>encounters</th><th>%</th></tr>
</thead>
<tbody>
<tr><td>'straight in': under 0.2s</td><td>91</td><td>62.8</td><td>70</td><td>17.5</td></tr>
<tr><td>'short': 0.2s to under 1s</td><td>44</td><td>30.3</td><td>151</td><td>37.7</td></tr>
<tr><td>'long': 1s or more</td><td>10</td><td>6.9</td><td>180</td><td>44.9</td></tr>
</tbody>
</table>

### 4.3 Challenges, by direction

A challenge is categorised by which way the defender is facing at the frame where their leg is closest to the carrier's feet. The angle used is the one between the direction that the defender's hips are facing and the line to the carrier. It is 0° for a defender directly facing the carrier, and 180° for one with their back to them.

![A typical challenge in each category](figures/fig4-challenge-examples.png)

**Figure 4.** A typical challenge in each category. Each is the challenge whose angle is closest to the category's median, out of those in which the defender's hips stay above 85% of their leg length, so that no one going to ground is shown, and both players have pose data.

In most challenges, the carrier is to the defender's side rather than in front of them (Table 5). The angle has a median of 66° (10th percentile 17°, 90th percentile 126°).

The defender has their back to the carrier in 10 of the 145 challenges. These are unlikely to be a case of erroneous swaps of the left and right hip labels in the pose data. Such a swap would turn the hips to face backwards but leave each foot pointing the way it was, and in all 10 the hips face within 52° of the direction the feet point, from heel to big toe, with a median of 9°. The hips also don't turn by more than 80° from one frame to the next in the half second either side, as they would probably do at the moment of this type of erroneous swap. That said, what these checks can't detect is the pose estimate placing the whole body, feet included, facing the wrong way. With the carrier behind them, the defender reaches back towards the carrier with a leg.

**Table 5.** Challenges by category. Percentages are of each match's challenges.

<table>
<thead>
<tr><th rowspan="2">challenge</th><th colspan="2">Match A</th><th colspan="2">Match B</th><th rowspan="2">median angle, both matches (°)</th></tr>
<tr><th>challenges</th><th>%</th><th>challenges</th><th>%</th></tr>
</thead>
<tbody>
<tr><td>'squared up': facing the carrier, under 45°</td><td>25</td><td>35.2</td><td>21</td><td>28.4</td><td>23</td></tr>
<tr><td>'side-on': the carrier to one side, 45° to 135°</td><td>39</td><td>54.9</td><td>50</td><td>67.6</td><td>84</td></tr>
<tr><td>'turned away': the carrier behind, over 135°</td><td>7</td><td>9.9</td><td>3</td><td>4.1</td><td>154</td></tr>
</tbody>
</table>

The defender uses the leg nearer the carrier in 119 of the 145 challenges (82%), and reaches across their body with the other leg in 26 (18%).

### 4.4 How encounters end

The defender or their team wins the ball in 33% of encounters with a challenge, compared to 20% of those without one (Table 6). With or without a challenge, the most common ending is the carrier completing a pass.

**Table 6.** How encounters end, according to the Dynamic Events data, pooled across both matches. Percentages are of each column's encounters. An ending comes from the on-ball engagement's own record where that gives one, and otherwise from the end of the carrier's possession.

<table>
<thead>
<tr><th rowspan="2">ending</th><th colspan="2">encounters with a challenge</th><th colspan="2">encounters without a challenge</th></tr>
<tr><th>encounters</th><th>%</th><th>encounters</th><th>%</th></tr>
</thead>
<tbody>
<tr><td>the defender wins the ball</td><td>9</td><td>6.2</td><td>17</td><td>4.2</td></tr>
<tr><td>the defender's team wins the ball</td><td>39</td><td>26.9</td><td>62</td><td>15.5</td></tr>
<tr><td>the defender or a teammate disrupts the carrier</td><td>7</td><td>4.8</td><td>18</td><td>4.5</td></tr>
<tr><td>foul</td><td>12</td><td>8.3</td><td>16</td><td>4.0</td></tr>
<tr><td>the carrier completes a pass</td><td>58</td><td>40.0</td><td>228</td><td>56.9</td></tr>
<tr><td>the carrier's pass is not completed</td><td>1</td><td>0.7</td><td>5</td><td>1.2</td></tr>
<tr><td>the carrier shoots</td><td>0</td><td>0.0</td><td>13</td><td>3.2</td></tr>
<tr><td>the carrier loses the ball, with no regain credited to the defender or their team</td><td>17</td><td>11.7</td><td>35</td><td>8.7</td></tr>
<tr><td>the carrier keeps the ball, and the two players meet again</td><td>2</td><td>1.4</td><td>2</td><td>0.5</td></tr>
<tr><td>other</td><td>0</td><td>0.0</td><td>5</td><td>1.2</td></tr>
<tr><td>total</td><td>145</td><td></td><td>401</td><td></td></tr>
</tbody>
</table>

The endings all come from the Dynamic Events data. Where the on-ball engagement's own `end_type` is one of `direct_regain`, `indirect_regain`, `direct_disruption`, `indirect_disruption`, or `foul_committed`, it gives the first four rows of the table, with both kinds of disruption in the third. Otherwise, the end type of the carrier's player possession gives it: a pass (with SkillCorner's `pass_outcome` for whether it was completed), a shot, a possession loss, or a foul suffered by the carrier, which is counted with the fouls.

## 5. Differences between position groups

The comparisons in this section pool both matches. Each share in Tables 8 to 11 was compared between one position group and the other two together, with Fisher's exact test: the share of encounters with a challenge, the share in each approach category (with no approach as one), the share followed by a challenge after each approach category, and, among challenges, the share in each hold category and in each challenge category. That makes 63 comparisons, and their p-values were adjusted with the Benjamini–Hochberg correction, which is defined in section 2 of this blog-paper, Definitions.

Two of the 63 differences have an adjusted p-value below 0.05, both in how the defender approaches (Table 7). Both appeared after the limit for a defender being in front of the carrier was narrowed from 60° to 30° (Revisions).

**Table 7.** The two differences between position groups with an adjusted p-value below 0.05. Shares are of each side's encounters.

| approach category | everyone else: share (%) | everyone else: encounters | centre-backs and full-backs: share (%) | centre-backs and full-backs: encounters | adjusted p-value |
| --- | --- | --- | --- | --- | --- |
| 'cutting across from the side' | 28 | 109 of 391 | 15 | 23 of 155 | 0.039 |
| 'stepping in from the front' | 1 | 5 of 391 | 7 | 11 of 155 | 0.039 |

None of the other 61 differences is confirmed: the smallest of their adjusted p-values is 0.06. Most of the comparisons rest on small counts, since many cells of Tables 9 and 10 hold fewer than 10 encounters, and at those sizes even a difference of 20 or 30 percentage points between groups can't be told apart from chance. The tables therefore describe where each group's encounters came from in these two matches, rather than establishing how the positions differ.

### 5.1 How often each group engages

Centre-backs have an encounter once every 13.4 minutes played, about half as often as full-backs (7.8 minutes) and everyone else (6.2 minutes), and a challenge once every 44 minutes, compared to once every 23 minutes for full-backs and 25 for everyone else (Table 8). These rates per minute aren't among the 63 comparisons, which are all shares of encounters. Within an encounter, centre-backs challenge in 31% and full-backs in 33%, compared to 24% for everyone else.

**Table 8.** Encounters and challenges by position group. Players are those with any minutes in the group's positions, not including goalkeepers.

| position group | players | minutes played | encounters | minutes played per encounter | challenges | minutes played per challenge | encounters with a challenge (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| centre-backs | 9 | 793 | 59 | 13.4 | 18 | 44.0 | 30.5 |
| full-backs | 9 | 749 | 96 | 7.8 | 32 | 23.4 | 33.3 |
| everyone else | 40 | 2,421 | 391 | 6.2 | 95 | 25.5 | 24.3 |

### 5.2 Approaches

For every position group, the most common approach is the one in which the defender runs beside the carrier in the same direction, at 32% of centre-backs' encounters, 48% of full-backs', and 31% of everyone else's (Table 9). Centre-backs have no approach in 17% of their encounters, compared to 6% for each of the other two groups.

**Table 9.** Encounters by approach category and position group. Shares are of the group's encounters, and minutes are the group's minutes played divided by its encounters in that row.

<table>
<thead>
<tr><th rowspan="2">approach</th><th colspan="3">centre-backs (59 encounters)</th><th colspan="3">full-backs (96 encounters)</th><th colspan="3">everyone else (391 encounters)</th></tr>
<tr><th>share (%)</th><th>followed by a challenge</th><th>minutes per encounter</th><th>share (%)</th><th>followed by a challenge</th><th>minutes per encounter</th><th>share (%)</th><th>followed by a challenge</th><th>minutes per encounter</th></tr>
</thead>
<tbody>
<tr><td>'chasing from behind': the defender is behind the carrier</td><td>14</td><td>4 of 8</td><td>99</td><td>21</td><td>5 of 20</td><td>37</td><td>26</td><td>25 of 103</td><td>24</td></tr>
<tr><td>'alongside': beside the carrier, both running the same way</td><td>32</td><td>9 of 19</td><td>42</td><td>48</td><td>15 of 46</td><td>16</td><td>31</td><td>29 of 123</td><td>20</td></tr>
<tr><td>'cutting across from the side': beside the carrier, running across or towards them</td><td>15</td><td>3 of 9</td><td>88</td><td>15</td><td>5 of 14</td><td>54</td><td>28</td><td>30 of 109</td><td>22</td></tr>
<tr><td>'backing off in front': in front of the carrier, both moving the same way</td><td>2</td><td>0 of 1</td><td>793</td><td>1</td><td>1 of 1</td><td>749</td><td>1</td><td>1 of 5</td><td>484</td></tr>
<tr><td>'stepping in from the front': in front of the carrier, moving across their path</td><td>8</td><td>0 of 5</td><td>159</td><td>6</td><td>4 of 6</td><td>125</td><td>1</td><td>2 of 5</td><td>484</td></tr>
<tr><td>'head-on': in front of the carrier, the two running at each other</td><td>7</td><td>2 of 4</td><td>198</td><td>2</td><td>0 of 2</td><td>375</td><td>4</td><td>5 of 15</td><td>161</td></tr>
<tr><td>no approach</td><td>17</td><td>0 of 10</td><td>79</td><td>6</td><td>2 of 6</td><td>125</td><td>6</td><td>2 of 24</td><td>101</td></tr>
<tr><td>no category: either player too slow</td><td>5</td><td>0 of 3</td><td>264</td><td>1</td><td>0 of 1</td><td>749</td><td>2</td><td>1 of 7</td><td>346</td></tr>
</tbody>
</table>

### 5.3 Holds and challenges

Full-backs and everyone else challenge within 0.2s of coming within 2m of the carrier in about two thirds of their challenges, and centre-backs in 7 of their 18 (Table 10). The median hold before a challenge is 0.24s for centre-backs, 0.14s for full-backs, and 0.16s for everyone else. One centre-back made 6 of the 18 challenges by centre-backs.

**Table 10.** Encounters by hold category and position group. Percentages are of each column's encounters. Holds with and without a challenge are measured differently (section 4.2).

<table>
<thead>
<tr><th rowspan="2">hold</th><th colspan="2">centre-backs</th><th colspan="2">full-backs</th><th colspan="2">everyone else</th></tr>
<tr><th>with a challenge (18)</th><th>without (41)</th><th>with a challenge (32)</th><th>without (64)</th><th>with a challenge (95)</th><th>without (296)</th></tr>
</thead>
<tbody>
<tr><td>'straight in': under 0.2s</td><td>39%</td><td>22%</td><td>66%</td><td>12%</td><td>66%</td><td>18%</td></tr>
<tr><td>'short': 0.2s to under 1s</td><td>61%</td><td>32%</td><td>28%</td><td>36%</td><td>25%</td><td>39%</td></tr>
<tr><td>'long': 1s or more</td><td>0%</td><td>46%</td><td>6%</td><td>52%</td><td>8%</td><td>43%</td></tr>
</tbody>
</table>

The direction that the defender faces in a challenge is similar for all three groups, with the carrier to the side in the majority of each group's challenges (Table 11).

**Table 11.** Challenges by category and position group. Percentages are of the group's challenges.

| challenge | centre-backs | full-backs | everyone else |
| --- | --- | --- | --- |
| 'squared up': facing the carrier, under 45° | 6 (33%) | 8 (25%) | 32 (34%) |
| 'side-on': the carrier to one side, 45° to 135° | 10 (56%) | 22 (69%) | 57 (60%) |
| 'turned away': the carrier behind, over 135° | 2 (11%) | 2 (6%) | 6 (6%) |

The endings of encounters were not compared between groups, because the 18 challenges by centre-backs are spread too thinly between them.

## 6. Discussion

### 6.1 Drawing alongside the carrier is the most common approach in every position

About a third of encounters begin with the defender running beside the carrier in the same direction, and it is the most common approach for centre-backs, full-backs, and everyone else. A defender of any position meets this situation more often than any other single kind of approach.

### 6.2 Two matches are too few to compare positions

The position groups are small: 59 encounters for centre-backs and 96 for full-backs, of which 18 and 32 have a challenge, and divided by approach category most combinations hold fewer than 10 encounters. At those sizes, a difference between two groups has to be very large to stand out from chance, so the lack of confirmed differences, beyond the two in section 5, says more about the size of the sample than about how positional groups defend differently. The descriptions in section 5 are a starting point for choosing which differences to test on more matches.

### 6.3 A challenge is the end of a longer movement

Most challenges start within 0.2s of the players coming within 2m of each other, after an approach of more than a second. The defender's body at the moment of the challenge is therefore likely to depend on the run that came before it. Appendix D found no distinctive groups among poses at a single frame, and this blog-paper hasn't tested whether poses are more alike within an approach category. 

### 6.4 Limitations

- **The data is two matches from one competition.** There are 9 centre-backs and 9 full-backs, with under cumulative 800 minutes for each group, and many of the cells in Table 9, which divides encounters by approach category and position group, hold fewer than 10 encounters, where one more challenge would change the rate by 10 percentage points or more. This also has obvious limitations on the ability to tell apart observed differences from chance.
- **The phase rules come from one person's assessment on a few dozen encounters**, and were not tested with any types of rater reliability measures.
- **The start and end of a hold depend on SkillCorner's possession times.** A possession recorded as starting late or ending early would cut a hold short, and this also has implications for doing similar work with a different provider.
- **Pose data is least accurate when players are close together**, which is also when the leg distance decides whether there is a challenge. After cleaning, the largest movement of a limb joint out and back between frames has a 99th percentile of 51cm in frames with another player within 1m, compared to 31cm in ordinary frames ([pose clean-up blog-paper](../005-pose-clean-up/pose-clean-up-ai.md)).
- **The approach categories depend on where their boundaries are drawn.** The angles spread continuously, so a different boundary moves encounters between categories: with 60° rather than 30° as the limit for a defender being in front of the carrier, 132 encounters were in front rather than 44. Each category is also decided from median angles over up to 3s, so an approach that curves from one category to another gets whichever its medians land in.
- **'Everyone else' is a broad group of all other positions** - of midfielders, wingers, and forwards -, who are likely to differ from each other as well as from defenders.

## 7. Implications

- **Training drills could recreate the situations that each position meets most often.** For any position, that would include defending while running beside the carrier, the most common approach in all three groups.
- **Measures of the body could be compared between encounters in the same phase and approach category.** A difference between two players would then reflect how they move, rather than the different situations they were defending in.

## Future points for research

- **A larger dataset.** In two matches the position groups are too small for the 63 comparisons between them to say much, because most rest on fewer than 10 encounters in a category, and the uncertainty in counts that small hides all but very large differences. More matches would show whether the differences in Tables 8 to 11 are real, including the two in section 5, allow how encounters end to be compared between positions, and allow a fresh sample to be marked by hand to test the rules, since every encounter marked so far was used to develop them.
- **Splitting up the 'everyone else' positional group**, into midfielders and forwards of different types. It seems particularly likely that wide midfielders/attackers and central midfielders would have a different distribution of challenge encounter types.
- **Measuring the body within each phase**, such as knee bend, trunk lean, and hip height through the approach and challenge.

## Sources

- **Data:** SkillCorner open data (https://github.com/SkillCorner/opendata), matches 1925299 (Brisbane Roar v Perth Glory, 2024-12-21) and 1996435 (Sydney FC v Adelaide United, 2025-02-01). Converted with `goalside v0.2.0` into the `skillcorner.pose`, `pose_frames`, `tracking`, `dynamic_events`, and `match_players` tables (Appendix A).
- **Earlier work:**
  - [Body horror: Finding thresholds and order for the adjustment of SkillCorner open body pose data](../005-pose-clean-up/pose-clean-up-ai.md), for the clean-up of the pose data and the errors at close range.
  - [Studs not quite on the ball: When and where SkillCorner's open data on-ball events happen, relative to ball position and the player pose data](../004-event-moments/event-moments-ai.md), for the distance between the ball and the pose data's feet.
- **Credit:** Data: SkillCorner open data (https://github.com/SkillCorner/opendata). Any figure or table taken from this blog-paper carries that credit.

## Appendices

### Appendix A: versions

The blog-paper's results come from `goalside v0.4.0`, reading these tables at these schema versions:

| Table | Schema version |
| --- | --- |
| `skillcorner.pose` | 1 |
| `skillcorner.pose_frames` | 1 |
| `skillcorner.tracking` | 1 |
| `skillcorner.dynamic_events` | 1 |
| `skillcorner.match_players` | 1 |

It cleans pose with `goalside v0.4.0`'s `goalside.skillcorner.clean` module and its `WORKING_METHOD`, fitting the bone lengths that paper 005's `bone-lengths.py` writes.

`goalside v0.4.0` converted them from this data:

| Data | Version | Checked |
| --- | --- | --- |
| SkillCorner open data | [`opendata` commit 4340d27](https://github.com/SkillCorner/opendata/tree/4340d274572876239c154c90bc507a9b3250a656) (2026-09-14) | The Dynamic Events CSVs and `match.json` match the commit by git hash, and the tracking files by their Git LFS SHA256 |
| Full body pose | SkillCorner's [opendata-bodypose](https://huggingface.co/datasets/SkillCorner/opendata-bodypose) dataset on Hugging Face | Each archive matches the size and SHA256 in `data/bodypose/MANIFEST.json` at the same commit, which `goalside` checks when it downloads it |

`goalside` downloads SkillCorner's files from the `opendata` repository's `master` branch. Reproducing the blog-paper after a later SkillCorner commit would mean taking the files from commit 4340d27, for example from a clone of `opendata` at that commit, and passing each to `goalside`'s converter functions as `source`.

### Appendix B: the analysis scripts

The analysis runs as seven scripts in this folder, in the order below, with one module beside them:

- `encounters.py` holds the phase rules and everything they read: each on-ball engagement's window and the carrier's possession from the Dynamic Events data, the defender's and the carrier's pose cleaned with `WORKING_METHOD`, the ball, the distance between the players, the timeline the rules work on, the rules themselves (`phase_bounds`, applied to each meeting by `possession_phases`), and the categories (`engagement_categories`). Appendix C describes the rules, and its Table C.1 lists the thresholds, each named as in the module.

Every script needs both matches' tables in `goalside`'s data directory (the `goalside.data_dir()` function), loaded as the README describes, and writes to `outputs/` in this folder. Paper 005's `bone-lengths.py` has to be run first, since `encounters.load_bone_lengths` reads the usual bone lengths it writes. Times are converted between the 10 frames per second of tracking and the Dynamic Events data and the 25 frames per second of pose with `goalside`'s `pose_frame` and `tracking_frame` functions.

#### B.1 The phase rules over every on-ball engagement

**Location.** `phases.py` in this folder. The results above come from `goalside v0.4.0`.

**How to run it.**

```
uv run python papers/006-engagement-phases/phases.py
```

It takes about two and a half minutes.

**Structure.**

```
main
  engagement_table(before=125, after=50)        # every on_ball_engagement in Matches A and B
      join_kept_possessions                     # a keep_possession touch < 1s after the carrier's own
      passes_to_carrier                         # when a teammate's pass that starts it was played
  for each chunk of 200 on-ball engagements:
    engagement_pose(chunk, WORKING_METHOD)      # cleaned defender and carrier, and the ball
    for each on-ball engagement:
      engagement_timeline(e, engagement_tracking(row), leg)   # per pose frame: distances
      phase_inputs(row, timeline, possession_ends())          # phase_bounds's arguments
      possession_phases(args, kwargs)           # phase_bounds for each meeting
      engagement_categories(bounds, ...)        # categories, for the encounters
      approach_details(bounds, args)            # gap at the approach's start, or why there is none
  join player_position from dynamic_events -> group
  for each variant of the challenge rule, over the close on-ball engagements:
    phase_bounds(..., variant) -> challenges added and lost                 (Table C.3)
```

**Steps.**

```
engagement_table:
    window = pose_frame(coalesce(frame_physical_start, frame_start)) - 125
             .. pose_frame(frame_end) + 50
    reception, possession_end = pose_frame(associated_player_possession_frame_start / _end)
    pass_played = pose_frame(previous possession's frame_end) where the linked possession's
        start_type == pass_reception and the latest possession ending before it, matched on
        (match_id, period), is a teammate's with end_type == pass
timeline, per pose frame t (seconds from the physical start):
    hips distance  = mean over t-2..t+2 of |midHip_d - midHip_c| (x, y) if all present,
                     else the tracking distance at tracking_frame(t) if both is_detected, else NaN
    leg distance   = min over defender knees, ankles, heels, toes and carrier ankles, heels, toes
                     of the 3D distance
    closing speed  = -(hips distance[t+1] - hips distance[t-1]) × 25 / 2
phase_bounds(meeting k):
    meetings = runs of hips distance < 2, merged if < 0.5s apart or no frame > 2 between,
               kept if they overlap (min(pass_played, reception), possession_end), start before
               possession_end, and have a frame from then on with the ball within 2.5m of the carrier
    e0 = meeting start (the first meeting: no earlier than min(pass_played, reception)), then the
         first frame from there with the ball within 2.5m of the carrier
    e1 = possession_end for the last meeting, else the next frame with hips distance > 2
    a0 = max(last frame closing <= 0.3m/s, last frame ball > 5m from carrier,
             previous meeting's end) + 1
    no_possession if a defender possession ends in [t[a0] - 1s, t[e1])
    closings = leg distance from > 1m to <= 0.35m; the latest that starts before possession_end,
               still within 1m at e0 if it started earlier, not a loose ball (leg nearer the
               ball than the carrier's hips at a start <= reception), and with the leg within
               1.2m of the ball -> challenge from max(start, e0) to
               min(leg next > 1m, possession_end + 0.3s)
    aerial if ball z > 1.2 at the leg's closest; not_close if several meetings, no challenge,
    and the leg never within 1m
engagement_categories:
    bearing, crossing = medians over the approach's last 3s (all of it if shorter; none without
        one) of |angle(carrier velocity, defender hips - carrier hips)| and
        |angle(carrier velocity, defender velocity)|, velocities over 9 frames, >= 1m/s;
        also each over the first and last thirds of that span
    hold type from (challenge_start or engagement_end) - approach_end
    body angle at the frame of the smallest leg distance within the challenge (challenge_frame)
```

**Outputs.**

- `phases.parquet`: one row per on-ball engagement and meeting, with `kept` true for the 546 encounters. Its columns are `match_id`, `event_id`, `spell`, `spells`, `player_id`, `close`, the flags `challenge`, `no_possession`, `aerial`, and `not_close`, the phase times in seconds from the physical start, `closest_leg_m`, `start_gap_m` and `no_approach_reason`, the categories and angles (`approach_type`, `approach_first`, `approach_last`, `bearing_deg` for where the defender is, `crossing_deg` for how the two are running, `hold_type`, `challenge_type`, `body_angle_deg`), `player_position`, and `group`.
- `sensitivity.parquet`: Table C.3.

**Reuse.** Every rule is in `encounters.py`, so another analysis of on-ball engagements can call `possession_phases` and `engagement_categories` directly.

#### B.2 The tables and the comparisons between position groups

**Location.** `tables.py` in this folder.

**How to run it.**

```
uv run python papers/006-engagement-phases/tables.py
```

It takes under a minute, after B.1.

**Structure.**

```
main
  verdict(phases)                    # the rows of Table 1, in the order the rules apply
  outcomes(phases)                   # challenge_outcome from end_type, the possession's end, pass_outcome
  counts(..., by match / with or without a challenge / group)   # Tables 1 to 6, 8 to 10
  minutes_played()                   # skillcorner.match_players, goalkeepers out          (Table 8)
  comparisons(kept)                  # Fisher's exact test, each group against the other two, on 63 shares;
                                     # Benjamini-Hochberg and Holm corrections               (section 5)
```

**Steps.**

```
verdict  = kept                                         -> an encounter
           spells == 0 and not no_possession            -> hips never within 2m
           spells == 0                                  -> no meeting during the carrier's possession
           no_possession                                -> the defender had the ball just before
           aerial / not_close                           -> aerial ball / a second meeting with no challenge
minutes  = sum of playing_time_total_minutes_played by player_role_acronym group
comparisons, for each group g against the other two:
    share with a challenge; share in each approach category (no approach as one); share with a
    challenge after each approach category; among challenges, share in each hold and challenge
    category -> fisher_exact(2 × 2), two-sided; then false_discovery_control(p, "bh") over all 63
```

**Outputs.** One CSV per table in `outputs/tables/`, `comparisons.csv` among them.

#### B.3 The figures

**Location.** `figures.py` in this folder.

**How to run it.**

```
uv run python papers/006-engagement-phases/figures.py
```

It loads and cleans the pose data of up to 80 candidate encounters, in under a minute, after B.1.

**Steps.**

```
Figure 1: the challenge closest to the median approach length, a hold of 0.5s, and the median
          challenge length, among those with one meeting, a hold of at least 0.2s, and the
          carrier's possession already started when the approach starts
Figure 2: the six approach categories, drawn without data
Figure 3: per category, the encounter whose two angles are closest to the category's medians, out
          of approaches of 1 to 2.5s whose first and last thirds share a category; origin = the
          carrier's midHip at the hold start, +x = the carrier's mean direction over the approach
Figure 4: per category, the challenge whose angle is closest to the category's median, without
          low hips; both players in the defender's facing frame at the leg's closest frame
each:     the first candidate whose players both have pose over all of its phases
```

**Outputs.** `fig1-phases.png` to `fig4-challenge-examples.png` in `figures/`, which the blog-paper embeds.

#### B.4 The ball's distance from the carrier

**Location.** `ball-to-carrier.py` in this folder.

**How to run it.**

```
uv run python papers/006-engagement-phases/ball-to-carrier.py
```

It takes about a minute.

**Steps.**

```
frames   = every player possession in Matches A and B, pose_frame(frame_start) .. pose_frame(frame_end)
distance = |ball (skillcorner.pose_frames) - the player's midHip| (x, y), per frame
print percentiles, and the share of frames and of possessions within 1.5, 2, 2.5, and 3m
```

**Outputs.** Printed only: the 2.5m limit for the hold and the figures in Table C.2.

#### B.5 Approaches longer than 3s

**Location.** `approach-last-3s.py` in this folder.

**How to run it.**

```
uv run python papers/006-engagement-phases/approach-last-3s.py
```

It takes under a minute, after B.1.

**Steps.**

```
for each approach longer than 3s: approach_type over all of it, and over its last 3s
print how many change, and draw the path diagrams of those that do
```

**Outputs.** `approach-last-3s-changes.png` in `outputs/`.

#### B.6 Challenges with the defender turned away

**Location.** `turned-away.py` in this folder.

**How to run it.**

```
uv run python papers/006-engagement-phases/turned-away.py
```

It takes under a minute, after B.1.

**Steps.**

```
at the frame of each challenge's smallest leg distance:
    hips v feet      = angle between facing_angle(hips) and the mean heel-to-big-toe direction of both feet
    hips v shoulders = angle between facing_angle(hips) and facing_angle(shoulders)
    largest turn     = largest change in facing_angle(hips) between consecutive frames within 0.5s
```

**Outputs.** Printed only, by challenge category, and for each challenge with the defender turned away.

#### B.7 Clustering pose at a single frame

**Location.** `clusters.py` in this folder.

**How to run it.**

```
uv run python papers/006-engagement-phases/clusters.py
```

It takes under a minute.

**Steps.**

```
close on-ball engagements = interplayer_distance_min < 1.5m; window = physical start - 25 .. frame_end + 24
anchors  = hips: frame of the smallest hips distance; foot: frame of the defender's nearer foot point
           closest to the ball; each searched between the physical start and frame_end
window   = rows -6 .. +3 around the anchor, in the defender's facing frame, mirrored so the
           carrier is on the defender's right; clustered rows -3 .. +2
distances = pose: mean distance over the 12 comparison points and rows; angle: |difference|;
            combined = each divided by its median, added
k-medoids for k = 2 .. 8, deterministic, scored by silhouette; and at the hips anchor, on the four
measures of challenge_measures plus the angle, each standardised by median and interquartile range
```

**Outputs.** `clusters_hips.parquet`, `clusters_foot.parquet`, and `clusters_measures.parquet` in `outputs/`, one row per usable on-ball engagement with its cluster at each k, and the printed silhouettes and cluster descriptions in Appendix D.

### Appendix C: the phase rules

#### C.1 How the rules work

The rules take each on-ball engagement in turn and work on a window from five seconds before SkillCorner's record of it starts to two seconds after it ends. They are in this folder's `encounters.py`, as `phase_bounds` for the phases and `engagement_categories` for the categories, and Appendix B describes the code. In outline, they work through the window in this order:

1. **Find the meetings.** A meeting is a spell in which the two players' hips are within 2m of each other. Spells less than 0.5s apart are merged, so that a distance hovering around 2m doesn't split one meeting into several.
2. **Start the hold.** The hold starts at the beginning of a meeting, but no earlier than the carrier's possession starts, or a teammate's pass to them is played, and no earlier than the ball is within 2.5m of the carrier.
3. **Trace the approach back from the hold.** The approach is the time just before the hold in which the gap between the players was closing at more than 0.3m/s and the ball was within 5m of the carrier.
4. **Look for a challenge.** A challenge is the defender's leg closing from over 1m to within 0.35m of the carrier's feet, with the leg within 1.2m of the ball at some point. It ends when the leg is next over 1m away, or 0.3s after the carrier's possession ends. Where there are several, the last is used, and the hold ends where it starts.
5. **Rule out what isn't the defender contesting the carrier's ball.** That is a defender who had the ball themselves within 1s before the approach, a ball over 1.2m high when the leg is closest, or a second meeting in the same possession with no challenge in which the leg never comes within 1m.
6. **Categorise.** The approach from its two angles over the approach or its last 3s, the hold from its length, and the challenge from the defender's facing at the frame where the leg is closest.

Three cases at the edges have rules of their own. A touch that SkillCorner records as a new possession less than 1s after the carrier's own is joined to it. A leg already going in when the carrier receives the ball counts, unless the defender's leg is nearer the ball than the carrier is, which makes it a contest for a loose ball. Where pose data is missing for either player, the distance between them comes from tracking, if the camera detected both.

**Table C.1.** Every threshold in the rules, with its name in `encounters.py`.

| threshold | value | step it is used in | name in the code |
| --- | --- | --- | --- |
| hips within | 2m | meetings, hold | `CHALLENGE_M` |
| meetings merged when apart for less than | 0.5s | meetings | `SPELL_GAP_S` |
| gap closing faster than | 0.3m/s | approach | `CLOSING_M_S` |
| ball within, for the approach | 5m | approach | `BALL_NEAR_M` |
| ball within, for the hold | 2.5m | hold | `BALL_HOLD_M` |
| leg closes from beyond | 1m | challenge | `LEG_FAR_M` |
| leg reaches within, of the carrier's feet | 0.35m | challenge | `REACH_M` |
| leg within, of the ball | 1.2m | challenge | `CHALLENGE_BALL_M` |
| challenge ends at most this long after the possession | 0.3s | challenge | `AFTER_POSSESSION_S` |
| defender's own possession ended within | 1s | ruling out | `DEFENDER_HAD_BALL_S` |
| ball higher than | 1.2m | ruling out | `AERIAL_M` |
| new possession joined to the carrier's within | 1s | edges | `KEPT_JOIN_S` |
| approach categorised over at most its last | 3s | categories | `APPROACH_WINDOW_S` |
| running direction needs a speed of at least | 1m/s | categories | `MIN_RUNNING_M_S` |
| where the defender is divided at | 30° and 120° | categories | `approach_type` |
| how the two run divided at | 60° and 120° | categories | `approach_type` |
| challenge angle divided at | 45° and 135° | categories | `challenge_type` |
| hold lengths divided at | 0.2s and 1s | categories | `hold_type` |

#### C.2 The alternatives the rules were chosen over

The rules went through ten drafts, each checked against the author's marks and by reviewing the challenges it found. The marks aren't published, so the reasons that rest on them are given without figures. Table C.2 lists the main choices: the first column is the alternative that was tried or considered and dropped, and the second is the rule that replaced it in the final version.

**Table C.2.** The alternatives that were dropped, and the rules that replaced them.

<table>
<thead>
<tr><th>alternative that was dropped</th><th>rule in the final version</th><th>why the final rule was chosen</th></tr>
</thead>
<tbody>
<tr><td>Whether the carrier has the ball is judged from the ball's distance to the players.</td><td>SkillCorner's possessions decide when the carrier has the ball.</td><td>The ball and the pose data are too far apart to time a touch by (section 3.2).</td></tr>
<tr><td>Whether there is a challenge is judged from how the two players move, such as their closing speed, their speeds, and their turns.</td><td>The leg's distance to the carrier's feet decides whether there is a challenge.</td><td>Of the measures compared on encounters the author had marked, the leg distance was the only one that separated the author's challenges from non-challenges better than chance.</td></tr>
<tr><td>A challenge is timed by the leg's distance to the ball.</td><td>A challenge is timed by the leg's distance to the carrier's feet, and the leg has to come within 1.2m of the ball at some point during it.</td><td>Timing by the leg's distance to the ball missed several of the author's marked challenges, because the ball and the pose data are too far apart (section 3.2), whereas the leg came within 1.2m of the ball in every marked challenge that the final rules agree with.</td></tr>
<tr><td>The encounter ends when the players are next over 2m apart.</td><td>The encounter ends with the challenge, or with the carrier's possession.</td><td>Ending it when the players are over 2m apart ran past the end the author marked, by up to about a second.</td></tr>
<tr><td>The hold can start whenever the players are within 2m while a teammate's pass to the carrier travels.</td><td>The hold can start once a teammate's pass to the carrier is played, but only with the ball within 2.5m of the carrier.</td><td>Without a limit on the ball's distance, holds started while the pass was still more than 5m away, in one case 28m. Over all 2,059 player possessions, the ball is within 2.5m of the player's hips in 97% of frames (Appendix B.4).</td></tr>
<tr><td>Each time the players' hips go over 2m apart, the next spell within 2m is a new meeting.</td><td>Spells within 2m that are less than 0.5s apart are one meeting.</td><td>Where the hips hovered around 2m, the gaps between spells were around a third of a second or less, and between separate meetings around half a second or more.</td></tr>
<tr><td>A defender is ruled out if their own possession ended in the second before the hold starts.</td><td>A defender is ruled out if their own possession ended at any time from 1s before the approach to the end of the encounter.</td><td>The longer window removed challenges in which the defender had just lost the ball to the carrier.</td></tr>
<tr><td>A challenge counts only if the leg starts going in during the hold.</td><td>A leg already going in when the carrier receives the ball also counts, unless it is nearer the ball than the carrier is.</td><td>Counting only legs that start going in during the hold removed challenges that the author judged legitimate on review. The final rule restores most of those, and none of the contests for a loose ball.</td></tr>
<tr><td>An approach is categorised from all of it, however long.</td><td>An approach longer than 3s is categorised from its last 3s.</td><td>The last 3s describe the run the defender challenges from. The cap changes the category of 6 of the 64 approaches longer than 3s (Appendix B.5): five with an angle over the whole approach within 6° of a boundary, and one in which the defender went from behind the carrier to beside them.</td></tr>
<tr><td>Categories are found by clustering the encounters.</td><td>Categories have fixed, round-number boundaries.</td><td>The angles spread continuously rather than forming groups (section 4.1 and Appendix D).</td></tr>
</tbody>
</table>

#### C.3 Sensitivity of the challenge count

Of the 145 challenges, 143 are in close on-ball engagements (Appendix D). Over those, moving each threshold of the challenge rule by 0.1m, or taking a 3-frame median of the leg distance first, changes the count as follows (Appendix B.1):

**Table C.3.** Challenges added and lost by each change to the challenge rule.

| change | challenges added | challenges lost |
| --- | --- | --- |
| leg distance reached (0.35m) + 0.1m | 20 | 0 |
| leg distance reached − 0.1m | 0 | 21 |
| leg distance closed from (1m) + 0.1m | 1 | 10 |
| leg distance closed from − 0.1m | 5 | 3 |
| leg to ball (1.2m) + 0.1m | 3 | 0 |
| leg to ball − 0.1m | 0 | 12 |
| 3-frame median of the leg distance | 2 | 10 |

The count is most sensitive to the leg distance that has to be reached, where 0.1m either way adds or removes about 15% of challenges.

### Appendix D: pose at the moment of the challenge

**Code.** `clusters.py` (Appendix B.7), run on the 453 close on-ball engagements, those in which SkillCorner's `interplayer_distance_min`, its closest distance between the two players, is under 1.5m.

**What was clustered.** At two anchor frames per on-ball engagement, the frame where the two players' hips are closest and the frame where the defender's nearer foot is closest to the ball, the defender's cleaned pose was put in their facing frame and mirrored so the carrier was on their right. Two distances between on-ball engagements were combined with equal weight: the pose over frames −3 to +2 around the anchor, as 12 comparison points (`comparison_points`), and the angle between the defender's facing and the line to the carrier. k-medoids clustering ran for k = 2 to 8, scored by the silhouette (from −1 to 1, higher when each on-ball engagement is closer to its own cluster than to the next). A second clustering, at the hips anchor, replaced the pose with four measures summed over several joints: hip height, foot reach, stance width, and trunk lean.

**What it found.**

- The combined clusters split on the angle. The best silhouette, 0.39 at the hips anchor and 0.36 at the foot anchor, came at k = 2, with a cluster of defenders squared up (a median angle of 36° and 27°) and one turned (107° and 85°).
- The pose alone carried little structure: a silhouette of 0.09–0.12 at the foot anchor for every k, and at the hips anchor a best split that separated 5 on-ball engagements with poor pose data from the other 434.
- On the four measures, the highest silhouette (0.69 at k = 2) split off 6 on-ball engagements with the hips low and poor pose data. Groups appeared only from k = 6, mostly ways of standing near the carrier, with the few defenders going to ground in clusters of their own.
- The two anchors rarely coincided (the same frame in 15% of on-ball engagements), and the defender's foot was a median of about 1m from the ball at the foot anchor, so the frame of contact itself is uncertain in this data.

**How it is used in this blog-paper.** The frame at which a challenge is categorised is set by the phase rules, and the category uses only the angle between the defender's facing direction and the line to the carrier, which is the one property of a single frame that separated on-ball engagements in the clustering.

## Revisions

**2026-12-25.** A defender is in front of the carrier when they are within 30° of the carrier's running direction, where the limit was 60°. Drawn on the pitch, several approaches in the three categories from in front had the defender 30° to 60° off the carrier's line and approaching from beside, while everything behind the carrier, beyond 120°, is out of the carrier's sight whatever the exact angle. The change moves 88 encounters: 53 from stepping in from the front and 8 from head-on to cutting across from the side, and 27 from backing off in front to alongside. Tables 3 and 9, Figures 2 and 3, the abstract's first and fourth findings, sections 4.1, 5, 5.2, 6.1, and 6.2, the limitations, the future points for research, and Appendix C change with it. Two of the 63 comparisons between position groups now have adjusted p-values below 0.05, where none did, and section 5 gives them in a new Table 7, so the tables after it are renumbered. The analysis was rerun with `goalside v0.4.0`, which writes the same table schema versions as v0.2.0, and every result that doesn't use the approach categories is unchanged.

**2026-11-29.** The limitation on pose data at close range quotes the pose clean-up blog-paper's 99th-percentile limb zigzag in close frames as 51cm, where it had 52cm, following that paper's revision of the same date, which pairs pose frames with tracking frames through `goalside`'s `tracking_frame` function. No result of this paper changes, because the bone lengths it takes from that paper's `bone_lengths.parquet` are the all-frames lengths, which the revision leaves as they were. In the same revision, `ball-to-carrier.py` takes each possession's first and last pose frame from `goalside`'s `pose_frame` function, where it had computed the same `floor(2.5 × frame + 0.5)` itself, and its output is unchanged.
