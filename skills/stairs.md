How to read each flight of a staircase from a plan and a section.

1. Find every sheet that draws the stair: `scripts.run("find", { set, pattern: "\\bup\\b|\\bdn\\b|stair|riser|tread|\\d+\\s*x\\s*\\d+" })`.
   A plan shows the flight from above; a section shows the rise and the levels at each end.
2. On the plan, put a box around one flight and run `scripts.run("stair", { set, view, box })`. Look at the crop
   it returns before trusting the run: some drawings draw the flight's two ends as step lines and some leave
   them out, and a handrail or wall face can join the run.
3. Each step line is a riser. n risers make n - 1 treads, and the spacing of the lines is the going. When the
   line at the top of the flight is the landing's edge or the upper floor's, it is still a riser.
4. The rise: a label such as `12 x 217` (12 risers of 217), `R=` on the plan, or the levels at each end on a
   section divided by the number of risers. These must agree: 12 x 217 = 2604.
5. Width: the length of the step lines. Direction: `UP` or `DN` and the arrow; it climbs from the arrow's tail.
6. Landings and turns: each flight separately, with the landing's size between two faces.
7. Report per flight: risers, treads, rise, going, width, from where to where in real mm, which way it
   climbs, and the level at each end, each with its sheet.
