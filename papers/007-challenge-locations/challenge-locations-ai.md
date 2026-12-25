---
goalside: 0.4.0
history:
- date: 2026-12-24
  event: published
- date: 2026-12-24
  event: revised
- date: 2026-12-25
  event: revised
---

# 'Where are we?': where defenders meet ball-carriers, on the pitch and relative to team shape

**Why study this?:** I would like to look at where the challenges happen, in absolute terms, by approach type, and relative to the defensive block.

---

## Abstract

This blog-paper looks at where defenders meet an opponent on the ball, both in absolute pitch location and relative to their team's defensive structure. 

It uses the 546 encounters from [our earlier blog-paper on splitting encounters into phases](../006-engagement-phases/engagement-phases-ai.md), 145 of which have a challenge. They come from two A-League matches, Match A (Brisbane Roar v Perth Glory, ID 1925299, 2024-12-21) and Match B (Sydney FC v Adelaide United, ID 1996435, 2025-02-01).

The findings:

- **Most encounters happen towards the sides of the pitch.** 75% are in one of the two outer thirds of the pitch's width, and nearly half (48%) are in the defending team's own third.
- **However, wide encounters are usually not outside the defensive block.** Fewer than half (43%) of the encounters in those outer thirds were outside the width of the defensive block.
- **The further in front of the carrier a defender approaches from, the nearer their own goal the encounter tends to be.** 61% of approaches from in front of the carrier happen in the defending team's own third, compared with 49% of those from beside and 37% of those from behind.
- **Location makes little difference to whether the defender makes a challenge.** They do so in around a quarter of encounters, whether those are near their own goal, in midfield, or out wide.

Looking at encounters relative to the defensive block gives a different picture from the pitch map alone, and the same could be true of other events.

## 1. Introduction

The [engagement phases blog-paper](../006-engagement-phases/engagement-phases-ai.md) looked at how a defender meets the player with the ball. It split each encounter into an approach, a hold, and a challenge, and sorted the approaches into six types, such as running alongside the carrier or chasing them from behind.

It didn't look at where any of this happened. A full-back chasing a winger towards their own penalty area and a striker chasing a midfielder near the halfway line are both counted as 'chasing from behind', but they are defending in different situations. Before looking at any one type of approach in more detail, it helps to know where on the pitch they happen.

An absolute position on the pitch is only part of that. Teams defend as a block: moving up, back, and across the pitch together as the ball moves. Two encounters could happen in the same area of the pitch near the touchline, one with the whole team shifted across in support and the other with the defender dragged out on their own. This blog-paper therefore looks at each encounter's place relative to the block as well as its place on the pitch.

It asks three questions:

1. Where on the pitch do encounters happen, and where do the ones with a challenge happen?
2. Where do they happen relative to the defending team's block?
3. Do the six types of approach happen in different places?

The encounters of every position are kept together (i.e. this blog paper doesn't look at differences between playing position groups), because the earlier blog-paper found that two matches gave too few per group for this to be useful analysis ([section 6.2 of that blog-paper](../006-engagement-phases/engagement-phases-ai.md#62-two-matches-are-too-few-to-compare-positions)).

## 2. Definitions

The first three definitions come from the [engagement phases blog-paper](../006-engagement-phases/engagement-phases-ai.md), which gives the full rules.

**Encounter.** One meeting of a defender and the player with the ball, the **carrier**, at close range (sections 2 and 3.2 of that blog-paper). The **defender** is whichever player is engaging the carrier, whatever position they play in.

**Challenge.** The part of an encounter in which the defender's leg goes in towards the ball (section 3.2 of that blog-paper). Not every encounter has one.

**Approach type.** The direction from which the defender closes in on the carrier, in six types (section 4.1 of that blog-paper). A defender is in front of the carrier when they are within 30° of the carrier's running direction, beside them from 30° to 120°, and behind them beyond that. Figure 1 shows each of them. There are 51 encounters without a type, because there was no approach or because one of the players was moving too slowly to have a running direction.

![Drawing of the six approach types, from above](figures/fig1-approach-types-drawn.png)

**Figure 1.** The six types of approach, seen from above with the carrier running to the right. Redrawn from Figure 2 of the [engagement phases blog-paper](../006-engagement-phases/engagement-phases-ai.md#41-approaches-by-direction).

**Location of an encounter.** The defender's position at the end of the approach, when the two players come within 2m of each other.

**(Defensive) Block.** The shape made by the defender's nine outfield teammates at that moment (Figure 2). The defender involved in the encounter is left out so that we can see whether they are inside the rest of the team's shape or have left it.

**Defensive and front lines.** The defensive line is halfway between the deepest and second-deepest of the nine teammates, and the front line is halfway between the two who are furthest forward. Using two players means that one player dropping off or pushing up alone moves the line less.

**Sides of the block.** The same principle applied to the width. Each side is halfway between the widest and second-widest teammate on that side of the block. A defender beyond either side is **wide of the block**.

**Back half and front half of the block.** The block is split in two at the midpoint between the defensive and front lines.

All of these depend on where players are standing at that moment, not on the positions they are listed in.

**Outline of the block.** The boundary of the shaded area in Figure 2, as if a band were stretched around the nine teammates. It follows the team's shape more closely than the lines and sides do, so it is used to measure how far a defender is from the rest of the team.

**Outer thirds.** The pitch divided into three lengthways strips, each 22.7m wide, gives two outer thirds and a central one.

**Detected and extrapolated positions.** SkillCorner's tracking data comes from the broadcast footage. A player in shot has a detected position, and a player out of shot has one that SkillCorner's model has estimated (section 2 of the [camera coverage blog-paper](../001-tracking-pose-coverage/tracking-pose-coverage-ai.md)).

**Median.** The middle value, with half of the measurements below it and half above.

![One encounter, with the block of the defender's nine teammates](figures/fig2-block-example.png)

**Figure 2.** The block in one encounter (Match B, `9_679`). The defender is within the width of the block and in its front half, but 3.8m outside its outline.

## 3. Data and methods

This section summarises what the analysis code does; Appendix B describes the code itself.

### 3.1 Data

There are 546 encounters, 259 in Match A and 287 in Match B, of which 71 and 74 have a challenge. The players' positions come from SkillCorner's tracking data, at 10 frames per second. They were read with `goalside v0.4.0`, an open-source package that converts providers' open data into tables (Appendix A).

Every encounter has a position for all ten of the defending team's outfield players. The defender's was detected in 541 of the 546 encounters, and their teammates' positions were detected 80% of the time. Section 5.3 covers what the other 20% means for the results.

### 3.2 Placing the encounters

Each encounter was placed on the pitch at the end of its approach, with the pitch turned so that the defending team's own goal is always on the left. The pitch was divided into nine zones, three along its length by three across its width.

The block was then drawn around the nine teammates at the same moment, and the encounter was placed in one of twelve zones: behind the defensive line, in the back half of the block, in its front half, or in front of the front line, and inside the block's width or wide of it on either side.

The block is a different size and in a different place in every encounter, so plotting the encounters where they happened wouldn't show where they were relative to the block. Figure 4 therefore moves them all onto one typical block, with its lines and sides at their median positions, and Figure 7 does the same with a typical block for each approach type.

Figure 2 shows how that works. The defender there is 31% of the way through the front half of the block, and 17% of the way across it from its right side. In Figure 4, the same encounter is drawn 31% of the way through the front half of the typical block, and 17% of the way across it. A defender outside the block is placed in the same way, between the edge of the block and the edge of the pitch.

## 4. Results

### 4.1 Most encounters are towards the sides of the pitch

Three quarters of encounters (408 of 546) happen in the outer thirds of the pitch, and nearly half (262) happen in the defending team's own third (Figure 3). Put those together and the two wide areas nearest a team's own goal, which are 22% of the pitch, have 38% of the encounters.

The pattern is similar in the two matches, with 72% of encounters in the outer thirds in Match A and 77% in Match B. Teams in Match A did more of their defending deep, with 53% of encounters in the defending third compared to 44% in Match B.

![Encounters and challenges on the pitch, with a table of the nine zones](figures/fig3-pitch.png)

**Figure 3.** Encounters on the pitch, from both matches. The share of all encounters is out of 546, and the share with a challenge is out of each zone's encounters.

### 4.2 Most encounters are still within the width of the block

Around a third of encounters (186, or 34%) are wide of the block. Of the 408 encounters in the outer thirds of the pitch, 231 (57%) are actually inside the block's width, and 299 (73%) have at least one teammate who is even closer to that touchline than the defender.

That is because the block moves across with the ball (Appendix C). When an encounter is in an outer third, the nearest side of the block is a median of 10m from that touchline, while the other side is 29m from the far one. In 390 of those 408 encounters (96%), the block had less space between it and the touchline on the encounter's side than on the other side.

From front to back, 82% of encounters are between the defensive and front lines (Figure 4), with more of them in the back half of the block (49%) than in the front half (34%). Another 12% are in front of the front line, and 5% are behind the defensive line. The defender had no outfield teammate behind them at all in only 15 of the 546 (3%).

![Encounters and challenges against the block, with a table of the twelve zones](figures/fig4-block.png)

**Figure 4.** Encounters within a typical block, from both matches. The share of all encounters is out of 546, and the share with a challenge is out of each zone's encounters. Encounters are moved from where they happened on the pitch to the equivalent place in the typical block (section 3.2).

### 4.3 Defenders are rarely far from the rest of the team

The defender in the encounter, who can be a player of any position, is inside the outline of the block in 45% of encounters, and within 4m of it in another 29% (Figure 5). They are more than 10m outside it in only 20 encounters (4%).

![Encounters by the defender's distance outside the block's outline](figures/fig5-distance.png)

**Figure 5.** How far outside the block's outline the defender is at the end of the approach, from both matches.

### 4.4 Each type of approach has its own tendencies across the pitch

The six types of approach are spread across the pitch in slightly different ways (Figure 6). The clearest pattern is in where the defender starts relative to the carrier. 61% of the 44 encounters in which the defender approaches from in front happen in their own third, compared with 49% of the 320 from beside, and 37% of the 131 from behind (Table 1).

![Encounters on the pitch, with one panel for each approach type](figures/fig6-approach-types.png)

**Figure 6.** Encounters on the pitch by approach type, from both matches.

**Table 1.** How the encounters of each approach type are shared between the thirds of the pitch, ordered by the share in the defending team's own third. Percentages are of the encounters in that row.

| approach | encounters | in the defending third (%) | in the middle third (%) | in the attacking third (%) |
| --- | --- | --- | --- | --- |
| 'chasing from behind': the defender is behind the carrier | 131 | 37 | 41 | 21 |
| 'cutting across from the side': beside the carrier, running across or towards them | 132 | 48 | 34 | 18 |
| 'alongside': beside the carrier, both running the same way | 188 | 50 | 36 | 14 |
| 'stepping in from the front': in front of the carrier, moving across their path | 16 | 50 | 44 | 6 |
| 'head-on': in front of the carrier, the two running at each other | 21 | 62 | 24 | 14 |
| 'backing off in front': in front of the carrier, both moving the same way | 7 | 86 | 14 | 0 |
| no type | 51 | 57 | 35 | 8 |
| all encounters | 546 | 48 | 36 | 16 |

Backing off in front is the most concentrated near goal, with 6 of its 7 encounters in the defending third, but it is too small a group to say much about on its own.

The rest of the team moves up and down the pitch with these encounters. The defensive line is typically further from its own goal when the defender approaches from behind (32m) than from beside (24m) or from in front (19m). Relative to the block, there is less to separate the types (Figure 7).

![Encounters against the block, with one panel for each approach type](figures/fig7-block-approach-types.png)

**Figure 7.** Encounters relative to a typical block for each approach type, from both matches. Encounters are placed in the same way as in Figure 4.

### 4.5 Location makes little difference to whether there is a challenge

The earlier blog-paper found that the type of approach makes little difference to whether a challenge follows (between 26% and 38% for each type), and the same is true of the location. Between 21% and 32% of encounters have a challenge in eight of the nine pitch zones (Figure 3). The ninth, in the centre of the attacking third, has 3 challenges from 21 encounters.

Being wide of the block doesn't change it much either, with a challenge in 31% of encounters there and in 24% of those inside its width. The share is highest behind the defensive line, where 12 of 30 encounters have a challenge, but that is too few to say with statistical certainty whether defenders there are really more likely to make one (although it seems plausible that that's the case).

## 5. Discussion

### 5.1 Wide on the pitch isn't always wide of the block

On a pitch map, these encounters look like defending that is done out at the edges. Relative to the block, more than half of the encounters in the outer thirds are inside the team's width, because the block has moved towards that side of the pitch as well.

That doesn't necessarily mean that the defender had direct help. A teammate who is closer to the touchline could be 20m up the pitch, and this blog-paper hasn't looked at the specific proximity of the nearest defensive teammate. What it does show is that 'wide' can mean two things: near the touchline, or away from the rest of the team. An encounter can be one without being the other.

### 5.2 Location and approach type go together, but one may not cause the other

Defenders chase from behind more often higher up the pitch, and approach from in front more often near their own goal. That could be because of the location itself, but it could also be that both come from the situation. One possible theory is that some of the chasing happens after the carrier has broken through a press, which would put the encounter high up the pitch and the defender behind the carrier at the same time. This blog-paper doesn't look at what happened before each encounter, so it can't separate the two.

It does mean that approach types shouldn't be compared as though everything else about them were equal. If later work finds that defenders move differently when chasing than when approaching from in front, part of that difference could come from where on the pitch the two tend to happen.

### 5.3 Limitations

- **The data is two matches, and four teams.** The approach types with the fewest encounters have only 7 and 16, so a handful more could change their percentages noticeably. No tests of statistical significance were run, and the results describe these two matches rather than defending in general.
- **The approach types depend on where their limits are drawn.** With 60° rather than 30° as the limit for a defender being in front of the carrier, as in the first version of the engagement phases blog-paper, the three types in front have 132 encounters rather than 44, and 62% of them are in the defending third, against 44% of those from beside and 37% of those from behind, so the order from behind to in front is the same with either limit. Each type is also decided from median angles over up to 3 seconds of the approach, so an approach that curves from one type to another gets whichever its medians land in.
- **One in five of the teammates' positions is an estimate.** The camera follows the ball, so the players it misses are mostly the ones far from it: the teammates it detected were a median of 15m from the defender, and the extrapolated ones were 29m away. That matters most for the edges of the block. The widest player on the far side was extrapolated in 26% of encounters, and the deepest player in 24%. The results do hold up when the camera saw most of the team. In the 269 encounters where at least eight of the nine teammates were detected, 35% are wide of the block and 44% are inside its outline, compared to 34% and 45% overall.
- **How many encounters are in each part of the block depends on how it is drawn** (Appendix B.2). Across the pitch, putting the sides at the single widest players would make 21% of encounters wide of the block, rather than 34%. From front to back, putting the lines at the single deepest and furthest forward players would move around 3% of encounters into the block at each end. The split between the back and front halves is the most sensitive, because the midpoint is a simple choice that doesn't follow where a team's midfielders are. With the lines at groups of players instead, the front half has more encounters than the back half.
- **Each encounter is a single snapshot.** It shows where the defender was when they got close to the carrier, but not how they got there. A defender 5m outside the block might have stepped out to meet the carrier, or might already have been out of position.

## 6. Implications

**Viewing events relative to the team's block can change how they look.** On the pitch map, the main pattern in these encounters is how many of them are out wide. Relative to the block, it is how many of them are within the team's shape or close to it. The same approach could be used for other events, such as where a team wins the ball back or where its opponents receive passes.

## Future points for research

- **What happens just before a defender chases from behind.** The seconds leading up to the encounter would show whether the carrier had just broken a press, or had received the ball in space.
- **How defenders leave the block.** Following the defender's distance from the outline over time would separate those who step out to meet the carrier from those who were already outside.
- **How much direct support the defender has.** The distance to the nearest teammates, and whether they are between the carrier and the goal, would show whether an encounter inside the block is any less isolated than one outside it.
- **A closer look at running alongside the carrier.** It is the most common approach, with 188 encounters, and 53 of those have a challenge. The body pose data could show what differs between those 53 and the other 135, such as how close the defender gets, how their body is turned, and when they choose to put a leg in.

## Sources

- **Data:** SkillCorner open data (https://github.com/SkillCorner/opendata), matches 1925299 (Brisbane Roar v Perth Glory, 2024-12-21) and 1996435 (Sydney FC v Adelaide United, 2025-02-01). Converted with `goalside v0.4.0` into the `skillcorner.tracking`, `pose_frames`, `dynamic_events`, and `match_players` tables (Appendix A).
- **SkillCorner's opendata README** (https://github.com/SkillCorner/opendata), for `is_detected`, which marks whether a player's position was detected or extrapolated.
- **Earlier work:** ['Crouch, pause, engage': splitting defensive encounters with ball-carriers into phases](../006-engagement-phases/engagement-phases-ai.md), for the encounters, the challenges, and the approach types, and [Lights, camera, action: SkillCorner open data camera coverage](../001-tracking-pose-coverage/tracking-pose-coverage-ai.md), for detected and extrapolated positions.
- **Credit:** Data: SkillCorner open data (https://github.com/SkillCorner/opendata). Any figure or table taken from this blog-paper carries that credit.

## Appendices

### Appendix A: versions

The blog-paper's results come from `goalside v0.4.0`, reading these tables at these schema versions:

| Table | Schema version |
| --- | --- |
| `skillcorner.tracking` | 1 |
| `skillcorner.pose_frames` | 1 |
| `skillcorner.dynamic_events` | 1 |
| `skillcorner.match_players` | 1 |

`goalside v0.4.0` converted them from this data:

| Data | Version | Checked |
| --- | --- | --- |
| SkillCorner open data | [`opendata` commit 4340d27](https://github.com/SkillCorner/opendata/tree/4340d274572876239c154c90bc507a9b3250a656) (2026-09-14) | The Dynamic Events CSVs and `match.json` match the commit by git hash, and the tracking files by their Git LFS SHA256 |
| Full body pose | SkillCorner's [opendata-bodypose](https://huggingface.co/datasets/SkillCorner/opendata-bodypose) dataset on Hugging Face | Each archive matches the size and SHA256 in `data/bodypose/MANIFEST.json` at the same commit, which `goalside` checks when it downloads it |

### Appendix B: the analysis scripts

The analysis runs as three scripts in this folder, in the order below, with three modules beside them:

- `locations.py` reads the encounters and finds the players' positions;
- `block.py` draws the two blocks from groups of players that section 5.3 compares with the blog-paper's, which comes from `goalside`'s `goalside.block`, as do the zones, the distance outside the outline, and the scaling onto a typical block;
- `figure_style.py` sets the figures' sizes and refuses to save one whose text is too small, cut off, or overlapping.

Every script needs both matches' tables in `goalside`'s data directory. The first also needs `phases.parquet`, which the engagement phases blog-paper's `phases.py` writes to its own `outputs/`. It is read from `../006-engagement-phases/outputs/`, or from the folder that the `PAPER_006_OUTPUTS` environment variable names. In the pseudocode, x runs from the defending team's goal line at −52.5 to the other at 52.5, and y from −34 on the defending team's right to 34 on its left.

#### B.1 Where each encounter is

**Location.** `encounter-locations.py`, which takes about two seconds.

**Steps.**

```
encounters  = phases.parquet where kept, joined to dynamic_events on (match_id, event_id)
start       = pose_frame(coalesce(frame_physical_start, frame_start))
at          = tracking_frame(start + round(approach_end × 25))
positions   = skillcorner.tracking on (match_id, period, frame = at), for the defender,
              the carrier, and the defending team's other players
turned      = (-x, -y) if the defending team's attacking_side == "right_to_left", else (x, y)
```

**Checks it prints.** The defending goalkeeper is at x < 0 in all 546 encounters, so the turning is right. The defender is a median of 1.91m from the carrier, as expected at the moment they come within 2m of each other.

**Outputs.** `locations.parquet`, one row per encounter, and `defending_players.parquet`, one row per encounter and player of the defending team.

#### B.2 The block

**Location.** `block-definitions.py`, which takes about 35 seconds. It places every encounter against four definitions of the block: the one used in this blog-paper; the outermost players, with the lines and sides at the single deepest, furthest forward, and widest players; and two with each line at the deepest player of a group of players and the sides at the widest players. The groups split the nine teammates into defence, midfield, and attack, either by their roles on the team sheet or by where they are standing, so that the players within each group are as close together as possible. The other three are there for the comparisons in section 5.3.

**Steps.**

```
defensive line = mean of the two smallest x of the nine
front line     = mean of the two largest x
midpoint       = mean of the defensive and front lines
sides          = mean of the two smallest y; mean of the two largest y
outside        = distance from the defender to the convex hull of the nine, 0 inside it
along          = how many of the two lines and the midpoint are at or behind the defender's x
                 (0 behind the defensive line, 1 back half, 2 front half, 3 in front of the front line)
across         = right of the sides, between them, or left of them
scaled         = the same share of the way between neighbouring markers, with the markers moved to
                 their median positions; the markers are the goal lines, the two lines, and the midpoint
                 along the pitch, and the touchlines and the two sides across it
```

**Outputs.** `block_candidates.parquet`, one row per encounter and version.

**Reuse.** The block, the zones, the distance outside the outline, and the scaling are `goalside.block`'s, which takes any position and any set of players, so they would work for other events and other providers' data.

#### B.3 The figures and tables

**Location.** `figures.py`, which takes about six seconds. It draws the figures into `figures/` and writes these tables to `outputs/tables/`:

- `against_the_block.csv`: the measures in sections 4.2 and 4.3, for all encounters and by approach type, match, team, and whether there is a challenge;
- `pitch_zones.csv`, `block_zones.csv`, and `by_match.csv`: the counts in Figures 3 and 4, and by match;
- `approach_types_by_third.csv`: the counts behind Table 1;
- `approach_types_by_team.csv`: the height of the defensive line by approach type and team;
- `detection.csv`: the detected and extrapolated positions in section 5.3;
- `block_definitions.csv`: the share of encounters in each part of the block by each definition, in section 5.3;
- `wide_thirds.csv`: the counts and typical blocks behind Figure 8, in Appendix C.

The encounter in Figure 2 is chosen by rule. Of those in which all ten outfield players were detected and the defender is outside the outline, it is the one nearest the median distance.

### Appendix C: the encounters in the wide thirds

Figure 8 shows the encounters in each of the two wide thirds of the pitch, on the pitch and against a typical block for that third. In both, the block has shifted across towards the encounters. For encounters in the left third, the block's left side is typically 11m from the left touchline, and its right side is 29m from the right touchline, and the right third is the mirror image of that. Even with that shift, 44% of the encounters in the left third and 43% of those in the right third are wide of the block.

![Encounters in the left and right thirds, on the pitch and against the block](figures/fig8-wide-thirds.png)

**Figure 8.** Encounters in the defending team's left third (top) and right third (bottom), from both matches. On the right, each third's encounters are drawn against a typical block for that third, with its lines and sides at their median positions for those encounters, and placed in the same way as in Figure 4 (section 3.2).

## Revisions

**2026-12-25.** The approach types follow the engagement phases blog-paper's revision of the same date, in which a defender is in front of the carrier within 30° of the carrier's running direction, where the limit was 60°. That moves 88 encounters from the three types in front to the two beside: 53 from stepping in from the front and 8 from head-on to cutting across from the side, and 27 from backing off in front to alongside. The abstract's third finding becomes a gradient from behind to in front rather than a contrast between chasing and backing off, which now has only 7 encounters. Figures 1, 6, and 7, Table 1, sections 2, 4.4, 4.5, 5.2, and 5.3, and the future points for research change with it, and every result that doesn't use the approach types is unchanged.

**2026-12-24.** The block used in the blog-paper, the one from the outermost players in section 5.3, the zones, the distance outside the outline, and the scaling onto a typical block now come from `goalside v0.4.0`'s `goalside.block` module, in place of the blog-paper's own code for them, so the blog-paper names `goalside v0.4.0` where it named v0.2.0. No result changes. `goalside` works in 64-bit numbers where the blog-paper's code kept the positions' 32-bit ones, which changes the lines, the sides, and the scaled positions by less than 0.1mm and moves no encounter to another zone.
