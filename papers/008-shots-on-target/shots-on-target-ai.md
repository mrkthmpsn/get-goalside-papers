---
goalside: 0.3.0
history:
- date: 2026-12-20
  event: published
---

# Safe hands: which goalkeepers hold on to more shots than expected?

**Why study this?:** To investigate which goalkeepers hold on to more shots than we'd expect, by modelling what happens to shots on target.

---

## Abstract

This blog-paper started with a question: which goalkeepers hold on to more shots than you'd expect? Answering it means knowing how often a given shot would normally be held, so most of the work went into a model of what happens to shots on target, whether they're scored, held, put out of play, or left loose.

The model is made from StatsBomb's open data: 24,207 shots on target from 2,844 matches, a mix of women's (10,778 shots) and men's (13,429). It looks at where each shot was taken from, where it was heading, and how fast it got there. Shot speed was a later addition to the model, and gave some interesting results.

The findings:

- **Faster shots are much harder to hold.** If every shot travelled at 12m/s, the model would expect 52% to be held. At 25m/s it would expect 21%.
- **Shot speed accounts for a gap in held shots between women's and men's football.** More shots are held in women's matches, including when the model compares shots with the same location and placement. But shots in women's matches in the data sample are also about 14% slower, and the gap disappears once the model includes speed.
- **Footedness barely adds anything to the model when it already has placement and speed.** Weaker-foot shots are a little slower and less often on target, but both differences are small.

## 1. Introduction

Most attention on goalkeepers understandably focuses on saves vs goals conceded. However, the type of save is rarely looked at, and these save types can have consequences in matches if goalkeepers take hold of the ball or parry out for a corner or, worse, into danger in the box.

Comparing goalkeepers on the shots they hold isn't straightforward, because some shots are much easier to hold than others (the same logic as general expected save models). A fair comparison needs an expectation for each shot: how often would a shot like this one normally be held?

Working that out for held shots alone would have been possible. But the things that make a shot easier or harder to hold, like where it's heading and how fast, are also likely to affect whether it's scored. It therefore made sense to model a regular post-shot expected goals-type model, along with other types of saves than holding the ball.

This blog-paper has four parts:

1. Making the model: what affects the result of a shot on target?
2. Adding shot speed: what does it change, and can a calculated speed be trusted? This is also where a difference between women's and men's football turned up, along with what explains it.
3. Stronger and weaker feet: does the foot used tell us anything that speed doesn't?
4. Results on the goalkeepers themselves: who holds more shots, and concedes fewer goals, than expected?

## 2. Definitions

**Shot on target.** A shot that was scored or saved. Penalties and penalty shootouts are left out.

**Result.** What happened to the shot, in five groups:

- **Goal.**
- **Held.** The goalkeeper ended up with the ball, including when they needed a second attempt.
- **Out of play.** The goalkeeper touched the ball out.
- **Loose, safe** and **loose, in danger.** The ball stayed in play after the save. Whether it was safe or in danger is StatsBomb's own label.

**Reach.** How far to the side of the goalkeeper the ball passed. It is measured straight across, parallel to the goal line, from where the goalkeeper was standing when the shot was taken to the ball's path (Figure 1). This assumes that goalkeepers mostly move sideways to get to a shot.

**Distance off the line.** How far in front of the goal line the goalkeeper was standing when the shot was taken.

**Distance inside the post.** How far inside the nearest post the ball was heading.

**Players in the channel.** How many players were within 1.5m of the straight line from the ball to the goalkeeper. They could block the goalkeeper's view.

![The inputs measured around the goal, seen from above](figures/fig1-inputs.png)

**Figure 1.** Reach, distance off the line, distance inside the post, and the channel between the ball and the goalkeeper. This is a drawing, not a real shot.

**Expected.** The model's average for shots like this one. If ten shots each have a 40% chance of being held, 4 are expected to be held.

**Prediction error.** How far the model's chances were from what happened, on matches it hadn't seen. The measure is called log loss, and lower is better. Giving every shot the overall share of each result scores 1.438.

**Like for like.** A comparison with everything else in the model kept the same. To compare women's and men's matches, for example, every shot is treated as though it came from a women's match, then as though it came from a men's match, and the model's two averages are compared.

**95% confidence interval.** Given in brackets after an estimate, and shown as a bar in the figures. The matches were drawn again at random at least 200 times, the estimate was worked out each time, and the interval holds the middle 95% of the answers. The intervals for goalkeepers come from a formula instead (section 3.4). Strictly, those are credible intervals, meaning that the true value has a 95% chance of being inside them if the model's assumptions hold.

**Underlying talent level.** How many shots a goalkeeper would hold, or keep out, compared with an average goalkeeper facing the same shots, if they faced so many that luck evened out. It can't be seen directly. What can be seen is what happened over the shots they did face, which is partly talent and partly luck.

**Median.** The middle value, with half of the measurements below it and half above.

## 3. Data and methods

This section summarises what the analysis code does; Appendix B describes the code itself.

### 3.1 Data

The matches come from [StatsBomb's open data](https://github.com/hudl/open-data), and cover 17 seasons across 13 competitions (Appendix A). There are 1,191 women's matches, from 2018/19 to 2025, and 1,653 men's matches, 1,551 of them from 2015/16. Two of the men's seasons cover one club only: Arsenal's 38 matches in the Premier League in 2003/04, and Bayer Leverkusen's 34 in the Bundesliga in 2015/16, which are the only Bundesliga matches from that season in the open data.

The matches were loaded with `goalside v0.3.0`, a Python package that downloads football open data and converts it into tables. Each table has a named, numbered schema version, which fixes its columns and types (Appendix A).

There were 25,157 shots on target to begin with. Taking out these left 24,207:

- 722 penalties and 102 shootout penalties;
- 77 saves recorded level with the shot or behind it, so the ball's direction couldn't be worked out;
- 49 shots without a recorded position for the goalkeeper.

### 3.2 The model

The model is a multinomial logistic regression, which gives each shot a chance of each of the five results, adding up to 100%. The results come from StatsBomb's labels: whether the shot was scored and, if it was saved, the outcome recorded for the goalkeeper's action. The model used:

- the distance and angle to goal;
- 'reach' (lateral distance between the goalkeeper and ball path), the goalkeeper's distance off the line, distance inside the post, and height;
- the shot technique, such as a header, a volley, or a lob, and whether it was a first-time shot or a direct free kick;
- whether the shot was deflected;
- the speed of the shot (section 3.3);
- the number of players in the channel between shot and goalkeeper;
- whether it was a women's or men's match. This follows [StatsBomb's research on gender-aware modelling](https://www.hudl.com/blog/analytics-and-modelling-in-womens-football), which found that an expected goals model with gender as an input predicted better than one that ignored it, and better than separate models for women's and men's shots.

Speed was added after the other inputs, and section 5 covers what it changed.

Some information was left out on purpose:

- **Anything about the save itself,** such as whether the goalkeeper dived. That describes what the goalkeeper did, and the model is meant to describe the shot they faced.
- **StatsBomb's label to signify that a shot was a 'one-on-one'.** This should be captured in the rest of the data being used.
- **StatsBomb's (pre-shot) expected goals figure,** which comes from a model of its own. As with the one-on-one label, the relevant information to this subject that a pre-shot xG might capture should be present in the raw data used in this model.

### 3.3 Shot speed

Speed was calculated as the distance the ball travelled along the ground divided by the time between the shot and the goalkeeper's action. For deflected shots, StatsBomb's recorded duration usually stops at the deflection, so the time to the goalkeeper's own event was used instead.

Some of the speeds aren't believable. 236 shots over 35m/s were given the typical speed for that kind of shot, and 502 under 5m/s were set to 5m/s, a boundary (somewhat arbitrarily) chosen as 'believable'. The model was also told which shots these were. The other 97% of speeds were left as they were, for reasons detailed in section 5.2.

### 3.4 Comparing goalkeepers with expected

Each goalkeeper's actual figures were compared with the model's expected ones, with all of their seasons together. The expected figures are the model's predictions for matches it hadn't seen (section 4.2), i.e. the shots from a match were not used in the version of the model that assessed that match.

Those differences show what happened, which isn't the same as a goalkeeper's underlying talent level. Over 60 shots, luck alone can put a goalkeeper well above or below expected. To allow for that, each difference was pulled towards zero to give a **best estimate** of the goalkeeper's talent level, measured as how far it is from average. The fewer shots they faced, the more it was pulled. It is always closer to zero than what happened, and both are shown in section 7. The 95% confidence interval around a best estimate covers the most likely values for that level. Of 438 goalkeepers in the data, 159 faced at least 60 shots, and only those are ranked.

## 4. Making the model

### 4.1 What affects the result

The further to the side the ball passes, the more often it is scored and the less often it is held (Figure 2). When it passes within 0.5m of the goalkeeper, 52% of shots are held and 9% are scored. At 2m to 3m, 27% are held and 49% are scored. 

This increase, particularly at the top end, may be due to circumstances when the goalkeeper is in a position where they are far more likely to struggle making saves, such as after a cut-back. It was decided not to try and account for goalkeepers being out of position in this model, mostly for simpler methodology.

The share that are parried out of play changes little with reach until the ball is more than 3m away, but it does change with height at a certain point. Above 1.8m, 30% of shots are parried out of play, which is at least double the share at any lower height. That makes sense if many of them are being tipped over the bar.

![What happens to shots on target, by reach and height](figures/fig2-reach-and-height.png)

**Figure 2.** The results of shots on target, by reach and by height, from 24,207 shots. Each bar adds up to 100% of the shots in that row, and shares under 9% aren't labelled.

Figure 2 shows one input at a time, without allowing for anything else that differs between the shots. The model can change one input while the others stay the same, which gives these effects:

- **Distance to goal.** If every shot were taken from 11m, the model would expect 21% to be held. From 25m it would expect 75%. A longer shot gives the goalkeeper more time.
- **Distance inside the post.** If every shot were heading 0.75m inside the post, 40% would be scored. At 3m inside it, 22% would be.
- **The goalkeeper's distance off the line.** With the goalkeeper 1m off the line for every shot, 22% would be scored. At 5m off it, 43% would be. Reach stays the same in both, so this isn't about the ball passing further away from them.
- **Headers.** If every shot were a header, the model would expect 52% to be held, against 35% if none were.
- **Players in the channel.** These made almost no difference. Going from none to three leaves the share of goals at 30%, and takes the share held from 37% to 36%.

### 4.2 How well it predicts

The model was tested with ten-fold cross-validation, grouped by match. The matches were split into ten groups, and for each group the model was made again from the other nine and used to predict that group's shots. Every shot was used as a test once, by a version of the model that hadn't been shown its match.

Those versions are used for testing and for the goalkeepers' expected figures in section 7. The effects described in the rest of the paper, such as those in section 4.1, come from one model made from all of the matches.

Knowing about the shot lowers the prediction error a lot, and adding speed lowers it again (Table 1).

**Table 1.** How far each model's chances were from what happened, over 24,207 shots.

| Model | Prediction error on unseen matches (lower is better) |
| --- | --- |
| The overall shares for every shot | 1.438 |
| Original model without shot speed | 1.060 |
| Model with shot speed | 0.986 |

The first row is a baseline that knows nothing about the shots. It gives all of them the same chances, which are the overall shares: 29% goal, 38% held, 14% out of play, 7% loose and safe, and 12% loose in danger.

A perfect score would be 0, for giving a 100% chance to the right result every time. No model could get near that, because two very similar shots can end in different ways, and there are five results to choose between.

What the model can do is get the chances right, and the final model does that well (Table 2 and Figure 3). For each result, the shots were sorted into five equal groups, from the fifth the model thought least likely to end that way to the fifth it thought most likely. In the fifth it thought most likely to be held, it expected 88% to be held, and 88% were. The biggest difference anywhere in the table is about 2 percentage points.

**Table 2.** The share of shots the model expected to end in each result and the share that did, on unseen matches. The groups are made separately for each result, and each has about 4,841 shots.

<table>
<thead>
<tr><th rowspan="2">Shots, grouped by the chance the model gave of each result</th><th colspan="2">Goal (% of shots)</th><th colspan="2">Held (% of shots)</th><th colspan="2">Out of play (% of shots)</th><th colspan="2">Loose, safe (% of shots)</th><th colspan="2">Loose, in danger (% of shots)</th></tr>
<tr><th>Expected</th><th>Happened</th><th>Expected</th><th>Happened</th><th>Expected</th><th>Happened</th><th>Expected</th><th>Happened</th><th>Expected</th><th>Happened</th></tr>
</thead>
<tbody>
<tr><td>Lowest fifth</td><td>1</td><td>1</td><td>2</td><td>3</td><td>2</td><td>1</td><td>1</td><td>1</td><td>2</td><td>2</td></tr>
<tr><td>Second</td><td>4</td><td>5</td><td>11</td><td>10</td><td>5</td><td>4</td><td>2</td><td>1</td><td>5</td><td>4</td></tr>
<tr><td>Third</td><td>16</td><td>15</td><td>30</td><td>28</td><td>10</td><td>10</td><td>4</td><td>4</td><td>9</td><td>8</td></tr>
<tr><td>Fourth</td><td>43</td><td>43</td><td>60</td><td>60</td><td>17</td><td>18</td><td>8</td><td>8</td><td>15</td><td>15</td></tr>
<tr><td>Highest fifth</td><td>83</td><td>84</td><td>88</td><td>88</td><td>35</td><td>36</td><td>19</td><td>19</td><td>30</td><td>31</td></tr>
</tbody>
</table>

![The model's chances against what happened](figures/fig3-calibration.png)

**Figure 3.** The figures in Table 2 as a chart. A dot above the dashed line means that the result happened more often than the model expected, and a dot below it means less often. The 95% confidence intervals are narrower than the dots.

Dots this close to the line are normal for this type of model with this many shots. It is fitted so that its chances match the overall shares, and each dot is an average over thousands of shots, so most of the luck evens out. It means that the chances can be taken at face value: of the shots given about a 60% chance of being held, about 60% were. It doesn't mean that the model knows how any one shot will end.

## 5. Adding shot speed

Speed was left out of the model to start with. StatsBomb's data doesn't include it, so it has to be calculated from how far a shot travelled and how long it took, and it wasn't clear whether the recorded times would be good enough for that.

It seemed worth testing, though, and it worked reasonably well. The predictions improved, and the results were interesting enough to have a section of their own.

### 5.1 Faster shots are held less often

As speed goes up, fewer shots are held, and more go out of play or come loose (Figure 4).

![The chance of each result by shot speed](figures/fig4-speed.png)

**Figure 4.** The model's average chance of each result if every shot had the same speed, with everything else about them unchanged.

Speed also explains part of what had looked like separate effects. Without it, the model would expect far more headers, volleys, and lobs to be held than other shots (Table 3). With it, those differences shrink, and lobs go from being held more often than a normal shot to less often.

**Table 3.** The share of shots the model would expect to be held if every shot were of that type, with everything else about them unchanged.

<table>
<thead>
<tr><th rowspan="2">Type of shot</th><th colspan="2">Expected to be held if every shot were of that type (% of shots)</th></tr>
<tr><th>Model without speed</th><th>Model with speed</th></tr>
</thead>
<tbody>
<tr><td>Header</td><td>66</td><td>52</td></tr>
<tr><td>Volley</td><td>50</td><td>42</td></tr>
<tr><td>Half volley</td><td>44</td><td>40</td></tr>
<tr><td>Lob</td><td>45</td><td>32</td></tr>
<tr><td>Normal technique</td><td>37</td><td>38</td></tr>
</tbody>
</table>

These types of shot are often slower. Headers, for example, have a median speed of 9.7m/s, against 19.0m/s for other shots. In the model without speed, some of the effect of being slow was counted as an effect of being a header.

An interesting finding in this data sample is that faster shots aren't scored more often. The expected share of goals is highest at around 16m/s and falls after that. One theory is that faster shots are generally less controlled.

Shots with the foot that nobody touched (goals, shots off target, and shots against the post) give that some support (Table 4). From 11m out and further, the fastest third of shots went off target more often than the middle third, and fewer of them were scored. Closer in than 11m, there was no clear difference. This may indicate that the theory has weight to it.

**Table 4.** Where untouched shots with the foot ended up, by distance and speed. The shots at each distance are split into equal thirds by speed, and the shares are of all the shots in that third. The rest hit the post.

<table>
<thead>
<tr><th rowspan="2">Distance from goal</th><th rowspan="2">Shots</th><th rowspan="2">Speeds in the middle third (m/s)</th><th colspan="3">Off target (% of shots)</th><th colspan="3">Scored (% of shots)</th></tr>
<tr><th>Slowest third</th><th>Middle third</th><th>Fastest third</th><th>Slowest third</th><th>Middle third</th><th>Fastest third</th></tr>
</thead>
<tbody>
<tr><td>Under 11m</td><td>4,164</td><td>10.1 to 14.4</td><td>45</td><td>42</td><td>40</td><td>51</td><td>53</td><td>54</td></tr>
<tr><td>11m to 16.5m</td><td>5,437</td><td>14.8 to 19.1</td><td>66</td><td>56</td><td>60</td><td>30</td><td>38</td><td>32</td></tr>
<tr><td>16.5m to 25m</td><td>8,389</td><td>17.8 to 21.9</td><td>84</td><td>80</td><td>85</td><td>12</td><td>15</td><td>9</td></tr>
<tr><td>25m to 60m</td><td>5,621</td><td>19.6 to 23.5</td><td>90</td><td>91</td><td>94</td><td>7</td><td>5</td><td>3</td></tr>
</tbody>
</table>

### 5.2 How far can a calculated speed be trusted?

The speeds depend on recorded times, and a small timing error matters much more for some shots than for others. Suppose a time is out by 0.1 seconds:

- A 20m shot that took 1 second was travelling at 20m/s. The error would make it 18m/s or 22m/s.
- A 6m shot that took 0.4 seconds was travelling at 15m/s. The error would make it 12m/s or 20m/s.

That difference makes it possible to estimate how big the timing errors are, without knowing the true time of any shot.

In statistical terms, this is estimating variance components: taking the total variation in something and working out how much of it comes from each source. Here the two sources are real differences between shots and errors in the timing.

**Step 1: work out a typical speed for each kind of shot.** This uses its distance, height, and technique, whether it was a header, and so on.

**Step 2: work out how long each shot should have taken.** This is its distance divided by its typical speed.

**Step 3: sort the shots into ten equal groups,** from the shortest expected time to the longest.

**Step 4: measure how much the speeds vary in each group.** In the group with the shortest times, around 0.24 seconds, speeds typically vary by about 50% around what is expected. In the group with the longest, around 1.33 seconds, they vary by about 18%. These are the ten dots in Figure 5.

**Step 5: split that variation into two parts.**

- **Real differences.** Some shots of the same kind are hit harder than others. This part is assumed to be the same size in every group.
- **Timing error.** This part is assumed to be the same number of seconds in every group, so it has a bigger effect on the speeds when the time is short.

**Step 6: find the two sizes that best match all ten groups together.** Any pair of sizes gives a curve. A bigger timing error makes the left of the curve steeper, and bigger real differences lift the whole curve. The curve that comes closest to the ten dots has real differences of 20% and a timing error of 0.12 seconds.

![How much speeds vary by expected flight time](figures/fig5-timing-error.png)

**Figure 5.** How much shot speeds vary around the typical speed, in ten equal groups of shots on target by expected flight time. Each dot is one group, and a higher dot means its speeds vary more. The solid curve is the best match to all ten, split into the part that comes from real differences between shots (grey) and what timing errors add on top of that (blue). The dashed curve is the best match when the group with the shortest times is left out.

**Step 7: check whether one group is deciding the answer.** Leaving out any one of the nine longer groups barely changes it. Leaving out the shortest changes it to 0.17 seconds, with a curve that passes much closer to the other nine dots. The timing error is probably above a tenth of a second, then, but the exact figure isn't secure.

The obvious use for this would be to adjust the speeds, by moving each one towards the typical speed for its kind of shot. Short shots would move the most, because their speeds are the least reliable. However, that made the predictions worse (Table 5).

**Table 5.** The model without speed, with speeds left alone, and with speeds adjusted for a timing error of 0.12 seconds. Impossible speeds are treated the same way in the last two. The shares are what the model would expect if every shot had that speed.

| Model | Prediction error on unseen matches (lower is better) | Expected to be held at 12m/s (%) | Expected to be held at 25m/s (%) |
| --- | --- | --- | --- |
| Without speed | 1.060 | n/a | n/a |
| With most shot speeds left alone | 0.986 | 52 | 21 |
| With fully adjusted speeds | 0.995 | 58 | 16 |

There are some possible theories for this. The timing error may be smaller than the estimate, so that adjusting the speeds removes real differences between shots. Or the recorded time may depend partly on the result. If held shots are timed slightly long, for example (imagine timing of a shot ending when ball first arrives at the goalkeeper's body vs when clear that they have held it), they would look slower than they were, and the speeds would seem to predict better than they should. This data can't separate the two, so the model uses the simpler version, with speeds left alone.

### 5.3 Speed accounts for the gap between women's and men's matches

In the matches in this data sample, 41% of women's shots on target are held, against 35% of men's. When shots are compared like for like, but without including speed, the gap is 8.4 percentage points (95% confidence interval: 7.4 to 9.6). On that evidence alone, it would look as though women's goalkeepers hold on to more shots.

Adding speed changes the view. Women's shots in the sample are about 14% slower than similar men's shots, and slower shots are held more often. With speed in the model, the gap is −0.6 points (95% confidence interval: −1.6 to 0.6), which is too close to zero to say that there is a difference either way (Figure 6).

![The gap in held shots between women's and men's matches](figures/fig6-women-and-men.png)

**Figure 6.** The share of shots on target that are held in women's matches minus the share in men's, with 95% confidence intervals. Above zero means more are held in women's matches.

## 6. Stronger and weaker feet

It would be natural to assume that a model like this should know whether a shot was taken with the player's stronger foot. It was left out of the first version because StatsBomb's event data doesn't have player-level footedness, so it has to be worked out from a player's passes. After that, the assumption was that it wouldn't add much once shot placement and speed were in the model. This section checks whether that assumption was right.

A player's stronger foot was taken as the one they passed with most. Players with fewer than 50 passes were left as unknown. Of 20,367 footed shots on target, 76% were with the stronger foot, 23% with the weaker, and 2% unknown.

Compared with similar shots with the stronger foot, weaker-foot shots are (with 95% confidence intervals in brackets):

- **slower,** by 3.3% (2.6% to 4.0%);
- **less often on target,** by 2.2 percentage points (1.2 to 3.3);
- **further inside the post,** by 0.11m (0.06m to 0.16m), for shots on target.

They don't pass clearly closer to the goalkeeper, though: the difference in reach is 0.03m, and could be zero (95% confidence interval: 0.08m closer to 0.02m further away). Blocked and deflected shots are left out of all of these. So the stronger foot is about both power and placement, although each difference is small.

Adding the foot to the model made very little difference, especially next to adding speed (Table 6). Just under half of what the foot offers is already covered by speed.

**Table 6.** How much the prediction error on unseen matches fell when each input was added.

| Added to the model | Fall in prediction error (higher is better) |
| --- | --- |
| Speed | 0.07413 |
| Foot, without speed in the model | 0.00142 |
| Foot, with speed in the model | 0.00082 |

Because it improves the predictions so little, it was left out of the final model.

## 7. The goalkeepers

### 7.1 Held shots

Jens Lehmann (Arsenal, 2003/04), Yoan Cardinale (Nice, 2015/16), and Solène Durand (Sassuolo, 2023/24) are the goalkeepers in the sample most likely to have an above-average underlying talent level for holding shots (Figure 7). Lehmann held 65 of 109 shots on target, when the model expected 48.

Most of these goalkeepers have only one season in the data. Courtney Brosnan is the main exception, with four: West Ham in 2019/20 and 2020/21, the Republic of Ireland at the 2023 World Cup, and Everton in 2023/24. Across them, Brosnan held 102 shots when 90 were expected.

![The goalkeepers most likely to have an above-average talent level for holding shots](figures/fig7-held.png)

**Figure 7.** The ten goalkeepers most likely to have an above-average underlying talent level for holding shots, out of 159 who faced at least 60 shots on target, in total and per 100 shots faced. The open circles are what happened, as the difference from what the model expected. The blue dots are the best estimates of talent level, and the bars are their 95% confidence intervals.

**Table 7.** The seven goalkeepers with at least 60 shots on target whose 95% confidence interval is entirely above zero for holding shots, starting with the most likely to have an above-average talent level. The held and expected columns are what happened, and the last column is the estimate of their talent level. Apart from the shots faced, every figure is per 100 shots on target faced.

| Goalkeeper | Team and season | Shots on target faced | Held (per 100 shots) | Expected to be held (per 100 shots) | Best estimate of talent level (held above average per 100 shots, with 95% confidence interval) |
| --- | --- | --- | --- | --- | --- |
| Jens Lehmann | Arsenal, 2003/04 | 109 | 59.6 | 44.4 | +9.8 (+4.1 to +15.6) |
| Yoan Cardinale | Nice, 2015/16 | 95 | 47.4 | 36.0 | +7.4 (+1.6 to +13.2) |
| Solène Durand | Sassuolo, 2023/24 | 127 | 49.6 | 40.8 | +6.2 (+0.9 to +11.5) |
| Łukasz Fabiański | Swansea, 2015/16 | 165 | 43.6 | 36.4 | +5.4 (+0.6 to +10.2) |
| Antonio Mirante | Bologna, 2015/16 | 132 | 40.9 | 33.1 | +5.6 (+0.3 to +10.8) |
| Aline Reis | Tenerife, 2023/24 | 95 | 43.2 | 35.0 | +5.6 (+0.1 to +11.1) |
| Aubrey Kingsbury | Washington Spirit, 2023 | 73 | 54.8 | 43.4 | +6.5 (+0.1 to +12.8) |

Reis's and Kingsbury's confidence intervals only just clear zero, so it is less certain that their talent level is above average.

Lehmann's figure may need some care. Arsenal's 2003/04 matches are the only ones in the data from before 2015/16, so part of it could be something about how those matches were recorded.

### 7.2 Goals

Samir Handanovič (Inter, 2015/16) and Jane Campbell (Houston Dash, 2023) are the most likely to have an above-average underlying talent level for preventing goals (Figure 8). Handanovič conceded 28 when 41.2 were expected, and Campbell conceded 15 when 26.0 were expected.

Those are the open circles in Figure 8, and they show what happened. The blue dots are the best estimates of how much of that came from talent level, once the part that could easily be luck is taken out. For Handanovič, 13.2 goals prevented becomes a best estimate of 3.3, and for Campbell, 11.0 becomes 2.0. Rebecca Spencer has the highest best estimate in total, with 4.1 goals prevented from 306 shots over five seasons with West Ham, Tottenham, and Jamaica.

![The goalkeepers most likely to have an above-average talent level for preventing goals](figures/fig8-goals.png)

**Figure 8.** The ten goalkeepers most likely to have an above-average underlying talent level for preventing goals, out of 159 who faced at least 60 shots on target, in total and per 100 shots faced. The open circles are what happened, as the difference from what the model expected. The blue dots are the best estimates of talent level, and the bars are their 95% confidence intervals.

Conceding 13 fewer goals than expected, as Handanovič did, is a much better season than average. But it was over 138 shots, and some of that difference could be luck. Based on this sample, it isn't possible to say for certain that Handanovič's underlying talent level for preventing goals is above average. The same goes for every other goalkeeper with at least 60 shots, because none of their 95% confidence intervals is entirely above zero.

Talent levels are harder to tell apart for preventing goals than for holding shots because they seem to differ less. The typical gap from average is estimated at around 1.5 goals per 100 shots, against 5 held shots per 100. The 95% confidence interval for the goals figure is 0.0 to 2.7, so this sample can't rule out that goalkeepers' talent levels for preventing goals are all about the same. For held shots it is 4.0 to 5.9.

### 7.3 One season to the next

If holding more shots than expected mostly came from a goalkeeper's underlying talent level, a goalkeeper above expected in one season should usually be above it in the next. Only nine goalkeepers have at least 30 shots in each of two back-to-back seasons, all of them in the FA Women's Super League between 2018/19 and 2020/21. That gives 15 pairs of seasons (Figure 9).

The correlation between one season and the next is 0.38, where 1 would be a perfect match and 0 no match at all. Its 95% confidence interval is −0.30 to 0.72, so this sample can't tell no match from a strong one. The result also depends on one goalkeeper: without Anke Preuß, who held far fewer shots than expected in both seasons, the correlation is −0.02.

That is too few goalkeepers to settle it. For now, the figures in sections 7.1 and 7.2 are a better description of what happened in those seasons than a guide to the next one.

![Held shots above expected in one season and the next](figures/fig9-seasons.png)

**Figure 9.** Held shots above expected per 100 shots on target in one season and the next, for goalkeepers with at least 30 shots in both. Each dot is a pair of back-to-back seasons by the same goalkeeper, so a goalkeeper with three seasons in a row has two dots: 15 pairs from nine goalkeepers. These are the plain differences between the shots held and the shots expected to be held in each season, not the best estimates of talent level in Figure 7. On the dotted line, a goalkeeper's two seasons would be exactly the same. Some of the dots are labelled with the goalkeeper and the two seasons being compared.

## 8. Discussion

### 8.1 What makes a shot hard to hold

It's no surprise that some shots are easier to hold than others. What the model adds is which things about a shot matter most. Going from 12m/s to 25m/s takes the expected share of held shots from 52% to 21%, going from 0.5m to 3m of reach takes it from 43% to 23%, and going from 11m to 25m from goal takes it from 21% up to 75%. However, it is slightly surprising that players in the channel between shot and goalkeeper make almost no difference in the model.

The things that make a shot more likely to be left loose in danger are a little different. These percentages are also what the model would expect:

- **Speed.** Faster shots are left loose in danger more often: 8% of them at 12m/s, and 20% at 25m/s.
- **Distance from goal.** Shots from closer in are left loose in danger more often: 24% from 6m, against 4% from 25m.
- **Reach.** Shots further from the goalkeeper are left loose in danger less often: 15% when the ball is heading straight at them, and 6% when it passes 3m to the side. That isn't because shots to the side are easier to deal with. At 3m, 56% would be scored, against 8% straight at the goalkeeper, so there are fewer saves of any kind.

Counting how many shots a goalkeeper holds, or how many they parry into danger, is therefore partly a count of the kinds of shot they faced.

### 8.2 Shot speed is a valuable part of modelling goalkeeper saves

Speed helped most with telling one kind of save from another. Take a shot that was held and one that wasn't, both picked at random. The model without speed gives the held shot the higher chance of being held 85% of the time, and the model with speed does so 89% of the time. The same test for goals gives 90% without speed and 91% with it. Where the shot is going and where the goalkeeper is standing already say a lot about whether it will be scored, and speed adds more about what kind of save it will be.

That matters when comparing groups of goalkeepers. Without speed, the model would have suggested that goalkeepers in women's matches are better at holding shots than goalkeepers in men's matches. With it, the difference turned out to be in the shots they were facing. That doesn't settle how women's and men's goalkeepers compare in general. It shows that a gap in the figures can come from something the model hasn't been told about.

The same problem could come up when comparing other populations whose shots differ in speed. Senior and youth football could be one example, although that hasn't been tested here. If the two populations have significantly different shot speed profiles, a model without speed would expect too few held shots from the one facing slower shots and too many from the one facing faster shots. On the face of it, this seems unlikely to make a difference within similar populations (e.g. within a league), but it could make a difference in pure descriptive terms for individual shots.

The speeds here are rough, because they come from the recorded times of events. They were still good enough to improve the predictions. Tracking data, which records where the ball is many times a second, should give better ones, and could help to answer the questions about timing in section 5.2. Tracking data has measurement error too, though. In two matches of SkillCorner's open data, the ball's position in the tracking data and in the body pose data was typically 0.20m to 0.24m apart, even when both had detected the ball ([Studs not quite on the ball](../004-event-moments/event-moments-ai.md), section 4.1).

### 8.3 Limitations

- **The speeds are calculated from times that can be wrong.** The estimated error is around a tenth of a second or more, which is a large part of a short shot's flight. It is assumed to be the same size for every shot, but it could differ by result, or between leagues if data collection or camera angles vary (this is speculation). If it does, some of the effect of speed on holding would really be timing. The comparison between women's and men's matches also depends on how the speeds are treated. With the adjusted speeds from section 5.2, the gap in held shots would be −4.6 points (95% confidence interval: −5.7 to −3.4) rather than −0.6, with more shots expected to be held in men's matches.
- **The sample is an awkward one.** It isn't huge, and very few goalkeepers have more than one season in it, which makes it hard to say whether their figures last. The women's and men's matches are also mostly from different years: nearly all of the men's matches are from 2015/16, and the women's are from 2018/19 onwards. Changes in how matches were recorded could look like differences between women's and men's football.
- **For saves, where the ball would have crossed the line is an estimate.** It continues the straight line from the shot through the save, so it ignores swerve. The height is the height at the save.
- **There may be features of a shot that affect the result and aren't in the model.** If a goalkeeper faces a lot of shots with one of those features, it would count for or against them. The confidence intervals allow for luck, but not for that.

## 9. Implications

**Held shots can be compared with expected levels.** The figures show who held more shots than expected in the seasons studied. However, there isn't enough data here to say for certain how much of that came from their underlying talent level, or whether the same goalkeepers would do well again the next season.

**A model of saves should include shot speed where it can.** Even speeds calculated from imperfect times improved this one a lot.

## Future points for research

- **More goalkeepers over more seasons.** That would show how much of a good season at holding shots comes from a goalkeeper's underlying talent level.
- **What separates a safe parry from a dangerous one.** Looking at the features of shots that are parried into danger, and where the line between safe and in danger falls, would show how much of it the goalkeeper could have changed.
- **Pressure on the shooter.** It isn't in this model, although some of its effect may already show up in the shot's speed and placement.
- **The goalkeeper's movement.** The model knows where the goalkeeper was when the shot was taken, but not whether they were moving, set, or off balance. That is something the goalkeeper does rather than part of the shot they faced, so it could help to explain why some hold more than expected.

## Sources

- **Data:** StatsBomb open data (https://github.com/hudl/open-data), 2,844 matches from the 17 seasons listed in Appendix A.
- **Earlier blog-paper:** [Studs not quite on the ball: When and where SkillCorner's open data on-ball events happen, relative to ball position and the player pose data](../004-event-moments/event-moments-ai.md), blog-paper 004, for the measurement error in the ball's tracked position.
- **Credit:** Data: StatsBomb open data (https://github.com/hudl/open-data). StatsBomb's README asks anyone publishing analysis to "please state the data source as StatsBomb and use our logo". Every figure drawn from the data carries StatsBomb's name and its `hudl-statsbomb-logo-default` logo, from its [Media Pack](https://statsbomb.com/media-pack/). Figure 1 is a drawing, not data, and carries neither. Anyone reusing a table from this blog-paper should add the same credit.

## Appendices

### Appendix A: versions

The blog-paper's results come from `goalside v0.3.0`, reading these tables at these schema versions:

| Table | Schema version |
| --- | --- |
| `statsbomb.matches` | 1 |
| `statsbomb.events` | 1 |
| `statsbomb.related_events` | 1 |
| `statsbomb.shot_freeze_frames` | 1 |

`goalside v0.3.0` converted them from this data:

| Data | Version | Checked |
| --- | --- | --- |
| StatsBomb open data | [`open-data` commit b0bc9f2](https://github.com/hudl/open-data/tree/b0bc9f22dd77c206ddedc1d742893b3bbe64baec) (2026-05-26), which `goalside v0.3.0` downloads by default | `goalside` downloaded every file from the commit by its full SHA, and `load_data.py` found all 2,844 matches |

The matches are these:

| Competition | Seasons | Matches in each season |
| --- | --- | --- |
| Women's Super League | 2018/19, 2019/20, 2020/21, 2023/24 | 107, 87, 131, 132 |
| Liga F | 2023/24 | 240 |
| NWSL | 2023 | 137 |
| Frauen-Bundesliga | 2023/24 | 132 |
| Serie A Women | 2023/24 | 130 |
| Women's World Cup | 2023 | 64 |
| Women's Euro | 2025 | 31 |
| Premier League | 2003/04 (Arsenal's matches), 2015/16 | 38, 380 |
| La Liga | 2015/16 | 380 |
| Serie A | 2015/16 | 380 |
| Ligue 1 | 2015/16 | 377 |
| World Cup | 2022 | 64 |
| Bundesliga | 2015/16 (Leverkusen's matches) | 34 |

### Appendix B: the analysis scripts

The scripts are in this folder, and run in the order below, each with `uv run python papers/008-shots-on-target/<script>` from the repository's root. `shots.py`, `speed.py`, and `model.py` are also modules that the others use, and `figure_style.py` sets the figures' sizes. StatsBomb's coordinates put every match on a pitch 120 long and 80 wide, and were converted to metres at 0.9144m per unit.

#### B.1 The shots and the model

**`load_data.py`** downloads and converts the 2,844 matches with `goalside`, then reads the shots, the goalkeeper event linked to each, and each player's passes by foot. It writes `data/shots.jsonl.gz` and `data/foot_passes.jsonl.gz`, and took 12 minutes, most of it downloading and converting. The other scripts read only those two files and each other's outputs.

**`shots.py`** sorts the shots into results and measures the inputs:

```
result        = goal, or from the goalkeeper event's outcome:
                Success, Saved Twice -> held;  Touched Out -> out of play
                In Play Safe -> loose, safe;   In Play Danger -> loose, in danger
crossing      = end of the shot for goals; for saves, the line from the shot through the save,
                carried on to the goal line
path          = the straight line from the shot to the crossing
reach         = sideways distance from the goalkeeper in the shot's freeze frame to the path,
                level with the goalkeeper
off the line  = goal line - goalkeeper
inside post   = min(crossing - near post, far post - crossing)
in channel    = other players within 1.5m of the segment from the ball to the goalkeeper
curve(x, knots) = x, and max(x - knot, 0) for each knot
```

The curves let an input have a different effect at different values, so that going from 0m to 1m of reach can matter more than going from 4m to 5m. The knots are at 6, 11, 16.5 and 25m for distance, 15, 25 and 40° for angle, 0.5, 1, 2 and 3m for reach, 1, 2, 3 and 5m for distance off the line, and 0.5, 1 and 2m for distance inside the post. Height is in the five bands of Figure 2.

**`model.py`** fits the model and tests it:

```
fit           = multinomial logistic regression on standardised inputs, with a ridge penalty of 1
groups        = each match put in one of ten groups at random
predictions   = for each group, a model fitted on the other nine
set to value  = one input changed to the same value for every shot, predictions averaged
```

It writes `outputs/predictions.pkl` and `outputs/scenarios.json`, and prints Tables 1 and 3.

**`calibration.py`** produces Table 2 and Figure 3. Its confidence intervals come from 2,000 draws of the matches.

#### B.2 Shot speed

**`speed.py`** calculates the speeds and estimates the timing error:

```
time          = goalkeeper event's timestamp - shot's timestamp
speed         = metres along the ground / time
typical speed = exp(regression of log speed on distance, header, first-time, free kick, gender,
                height band, technique), fitted on speeds of 5 to 35m/s
used          = typical speed if speed > 35; 5 if speed < 5; otherwise speed
                added as a curve with knots at 12, 16, 20 and 25m/s, and two flags

spread(group) = 1.4826 x median distance of log(speed / typical speed) from its own median
timing error  = least squares over the ten groups: spread² = real² + (error / expected time)²
adjusted      = typical x (speed / typical) ^ (real² / (real² + (error / expected time)²))
```

**`timing.py`** produces Figure 5's estimates, the check with each group left out, and Table 5. **`adjustment.py`** produces the confidence interval for adjusted speeds in section 8.3. **`speed_options.py`** and **`fast_speeds.py`** compare other ways of treating impossible speeds. Moving the upper limit between 25m/s and 60m/s kept the prediction error between 0.986 and 0.988.

**`control.py`** produces Table 4, splitting untouched shots with the foot into thirds by speed within each band of distance.

**`gender.py`** produces section 5.3, in about 26 minutes with 200 draws. The like-for-like difference in speed is a regression of log speed on the shot's features, which includes goals, shots off target, and shots hitting the post as well as saves.

#### B.3 Stronger and weaker feet

**`footedness.py`** sets each player's stronger foot, and **`footedness_test.py`** compares the feet and produces Table 6:

```
stronger foot = the foot with more passes, from 50 passes or more with a recorded foot
speed         = regression of log speed on distance, angle, first-time, free kick, technique,
                height band, gender, saved or not, and foot
on target     = logistic regression on distance, angle, first-time, free kick, technique,
                gender, and foot
placement     = linear regressions of reach and distance inside the post on the same
model         = four versions on the same ten groups: neither, foot, speed, both
```

#### B.4 The goalkeepers

**`keepers.py`** produces sections 7.1 and 7.2, and **`seasons.py`** produces section 7.3 and the pairs in Figure 9:

```
difference    = actual - expected (or expected - actual for goals), from the unseen predictions
spread        = how far goalkeepers' talent levels differ, estimated from all 438
real          = (spread x shots)²
chance        = sum of p x (1 - p) over the goalkeeper's shots
best estimate = difference x real / (real + chance)
interval      = best estimate ± 1.96 x sqrt(real x chance / (real + chance))
order         = the probability that the true difference is above zero
```

#### B.5 The figures

**`figures.py`** draws the figures into `figures/`, and **`draft_numbers.py`** prints the counts quoted in the text that the other scripts don't.

## Revisions

None since publication.
