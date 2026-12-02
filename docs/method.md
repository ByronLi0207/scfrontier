# Sharp erasure frontiers for synthetic controls

ByronLi0207

An erasure frontier gives the smallest spillover budget that makes a zero post-policy gap feasible at each level of pre-policy fit slack. The inputs are a fixed outcome panel and a set of directions and relative magnitudes allowed for donor spillovers. A finite point on the frontier comes with donor weights and signed spillovers that produce zero.

## Weight and spillover constraints

Let $x$ be the treated unit's pre-policy outcome vector and $X$ the pre-policy matrix with one column per donor. Let $y$ and $z$ be the treated and donor mean outcomes over the selected post-policy window. Write $w$ for the donor weights. The smallest worst-month pre-policy error and the admissible weight set at additive slack $d$ are

$$
e_* = \min_{w\ge 0,\ \mathbf{1}^\top w=1}\|x-Xw\|_\infty,
\qquad
\mathcal W_d=\{w\ge 0:\mathbf{1}^\top w=1,\ \|x-Xw\|_\infty\le e_*+d\},\qquad d\ge 0.
$$

The minimization for $e_*$ is a linear program after adding a nonnegative error variable and bounding both signs of each residual. The set $\mathcal W_d$ is a nonempty compact polytope. Several weights can tie for the best fit, in which case $\mathcal W_0$ includes every minimizer.

Write $b=z-z^0$ for the donor outcomes' signed departures from their no-policy values $z^0$. For a radius $r\ge 0$ and two fixed nonnegative exposure vectors $a^-$ and $a^+$, use the box

$$
\mathcal B_r=\{b:-ra^-\le b\le ra^+\}.
$$

A zero coordinate in $a^-$ rules out a decline for that donor. A zero coordinate in $a^+$ rules out an increase. A binary exposure vector lets $r$ be the largest allowed shift in the outcome's units for each selected donor. Nonbinary entries scale the allowed shifts. Every vector inside the box is allowed, including the case where some exposed donors have no spillover. This is a componentwise constraint on feasible shifts.

The observed gap at $w$ is $G(w)=y-z^\top w$. The gap after removing donor contamination is

$$
\Delta(w,b)=y-(z-b)^\top w=G(w)+b^\top w.
$$

A negative $b_j$ raises donor $j$'s reconstructed no-policy outcome and reduces the adjusted gap by $w_j|b_j|$.

## Sharp adjusted gap interval

**Proposition.** For any $d,r\ge 0$, the attainable set of $\Delta(w,b)$ for $w\in\mathcal W_d$ and $b\in\mathcal B_r$ is the closed interval $[L_d(r),U_d(r)]$, where

$$
L_d(r)=\min_{w\in\mathcal W_d}\{G(w)-r(a^-)^\top w\},\qquad
U_d(r)=\max_{w\in\mathcal W_d}\{G(w)+r(a^+)^\top w\}.
$$

**Proof.** The weights are nonnegative. At each $w$, taking $b=-ra^-$ attains the smallest correction and taking $b=ra^+$ attains the largest. Optimizing these linear expressions over the compact weight set gives optimizers $w_L,w_U$ and the endpoints above. For $\lambda\in[0,1]$, interpolate the two pairs $(w_L,-ra^-)$ and $(w_U,ra^+)$ with weight $\lambda$. Both component sets are convex, so the interpolated pair is admissible. Its adjusted gap is continuous in $\lambda$ and attains every value between the endpoints. $\square$

Both endpoints require only linear programs. The interval contains zero exactly when $L_d(r)\le 0\le U_d(r)$. Enlarging either $d$ or $r$ nests the feasible sets, so the erasure radius is nonincreasing in $d$. The no-spillover slack for erasure can also be found directly. Minimize $\|x-Xw\|_\infty$ on the simplex with the additional equality $z^\top w=y$, then subtract $e_*$. If that equality is infeasible on the simplex, no amount of slack alone can erase the gap.

## Minimum signed spillover and its witness

Define $r_*(d)=\inf\{r\ge 0:L_d(r)\le 0\le U_d(r)\}$, using $+\infty$ for an empty set. First evaluate the interval at $r=0$.

- **Zero already attainable.** If $L_d(0)\le 0\le U_d(0)$, solve the feasibility problem $w\in\mathcal W_d$, $z^\top w=y$. This supplies a witness at $r_*(d)=0$ with $b=0$, even if that weight puts no mass on exposed donors.
- **Every observed gap positive.** Take $\sigma=+1$ and $a=a^-$. Erasure uses the downward capacity $s(w)=a^\top w$. If that capacity is zero for every admissible $w$, there is no finite threshold. For example, upward-only exposure cannot erase an entirely positive interval, and a donor permitted to decline cannot help if its weight must be zero.
- **Every observed gap negative.** Take $\sigma=-1$ and $a=a^+$. Erasure uses the upward capacity $s(w)=a^\top w$. If all such capacities are zero, there is no finite threshold. Downward-only exposure pushes these gaps farther from zero.

In the two strict-sign cases, $h(w)=\sigma G(w)>0$ for all admissible weights. At a weight with $s(w)>0$, zero first becomes possible at $h(w)/s(w)$. At a weight with $s(w)=0$, that same nonzero gap cannot be erased. It follows that when some relevant exposure is reachable,

$$
r_*(d)=\min_{w\in\mathcal W_d,\ s(w)>0}\frac{h(w)}{s(w)}.
$$

The minimum is attained even though $\{w:s(w)>0\}$ can be relatively open. Compactness gives $m=\min_{\mathcal W_d}h(w)>0$. Pick any $w_0$ with $s(w_0)>0$ and set $R=h(w_0)/s(w_0)$. Every candidate with ratio at most $R$ satisfies $s(w)\ge m/R>0$. This nonempty sublevel set is compact, and the ratio is continuous there.

An original-weight computation starts with any feasible $w$ with $s(w)>0$ and its ratio $r=h(w)/s(w)$. Solve

$$
q(r)=\min_{u\in\mathcal W_d}\{h(u)-rs(u)\}.
$$

A negative optimum supplies a weight $u$ with positive exposure and a strictly smaller ratio $h(u)/s(u)$. A certified nonnegative lower bound for $q(r)$ shows that every feasible ratio is at least $r$. Together with the ratio witness this establishes optimality. The general solver uses this original-weight computation and compares the witness with a linear-program dual bound. [Dinkelbach, fractional programming](https://pubsonline.informs.org/doi/10.1287/mnsc.13.7.492)

For exact enumeration on small polytopes, the ratio can be minimized over vertices with positive exposure. For any convex mixture of vertices, a lower bound $h(v)\ge r\,s(v)$ at the exposed vertices extends to unexposed vertices because $h(v)>0$ there. Linearity extends the bound to the mixture. An exposed vertex with ratio $r$ then attains it.

With one distinct nonzero pre-fit residual row, the admissible set is the simplex intersected with a slab. A vertex is either an original simplex vertex inside the slab or where an edge meets one face. At zero tolerance the faces coincide. These candidates can be checked directly with exact rational arithmetic, including cases where a cap makes a positive donor weight smaller than a floating-point LP's coefficient cutoff. The exact path represents the supplied outcomes as rationals before forming differences, so a small treated outcome survives cancellation between large donor outcomes.

The zero-spillover fit cap uses a separate simplex slice, $g^\top w=0$ with $g_j=y-z_j$. Its vertices are individual donors with $g_j=0$ and two-donor mixtures whose gaps straddle zero. At a point with at least three positive weights, the two equality constraints admit a nonzero perturbation on that support in both directions, so such a point cannot be a vertex. The original feasible set is therefore the convex hull of the matching donors and bracketing pairs. Minimizing the maximum pre-policy error over convex combinations of their pre-policy residual vectors gives the same fit cap as imposing the post-policy equality in the original weight coordinates. The implementation forms each pair and its residuals using the supplied outcomes as rationals, then solves the residual fit and checks the achieved cap using the reconstructed mixture. This avoids losses when a floating-point LP drops a small coefficient of the post-policy equality.

Adding a common constant to the supplied post-policy outcomes leaves each $G(w)$ unchanged on the simplex. To preserve this invariance numerically, the floating-point objective centers donor outcomes before adding spillover. The implementation retries marginal cases with rational vertices when enumeration is tractable. The LP path checks primal and dual bounds to numerical precision. [Boundary regressions](evidence/tests/test_frontier.py).

An equivalent lifted computation sets $E=e_*+d$, $v=w/s(w)$ and $t=1/s(w)$. The Charnes–Cooper transformation yields the linear program

$$
\begin{aligned}
\text{minimize}_{v,t}\quad &\sigma(yt-z^\top v) \\
\text{subject to}\quad &-Et\mathbf{1}\le xt-Xv\le Et\mathbf{1},\\
&\mathbf{1}^\top v=t,\qquad a^\top v=1,\qquad v\ge 0,\quad t\ge 0.
\end{aligned}
$$

Every feasible $w$ with $s(w)>0$ maps to a feasible pair $(v,t)$ with objective $h(w)/s(w)$. Conversely, $a^\top v=1$ implies $v\ne 0$, so $t=\mathbf{1}^\top v>0$. Dividing the fit constraints by $t$ then gives $w=v/t\in\mathcal W_d$, with $s(w)=1/t$. This proves equivalence, including infeasibility when no admissible weight has positive relevant exposure. [Charnes and Cooper, fractional programming](https://onlinelibrary.wiley.com/doi/10.1002/nav.3800090303)

At an optimizer $w_*$, a witness is $b_*=-\sigma r_* a$. It is in the directional box and satisfies $G(w_*)+b_*^\top w_*=0$. A witness can be audited by checking simplex membership, the realized maximum pre-policy residual, the signed spillovers, the observed gap, the weighted correction, and their sum. Several minimizers may yield different valid witnesses. For a strictly positive no-spillover interval and a finite positive frontier, the lower endpoint touches zero at the frontier. A larger radius permits a strictly negative gap by applying a larger decline at the same witness weights. The analogous statement reverses the signs for a strictly negative interval.

## Analytic comparison of the three diagnostics

Take one pre-policy row $X=(1,0)$ and $x=1/2$. Set $y=7/10$, $z=(0,1)$, $d=1/10$, $a^-=(1,0)$ and $a^+=(0,2)$. The admissible weights are $(q,1-q)$ for $q\in[2/5,3/5]$, with $G(q)=q-3/10$. The best-fit weight has $q=1/2$. Consider the radius $r=1/4$.

| Diagnostic | Weight and spillover constraints | Smallest adjusted gap |
| --- | --- | ---: |
| Vary weights | $w\in\mathcal W_d$, $b=0$ | $1/10$ |
| Vary spillover | $q=1/2$, $b\in\mathcal B_r$ | $3/40$ |
| Vary both | $w\in\mathcal W_d$, $b\in\mathcal B_r$ | $0$ |

The joint lower endpoint minimizes $(1-r)q-3/10$. At $r=1/4$ it vanishes at $q=2/5$. The joint upper endpoint maximizes $q-3/10+2r(1-q)$, giving $1/2$ at $q=3/5$. The ratio $G(q)/q=1-(3/10)/q$ is increasing on the admissible interval, so the erasure radius is exactly $1/4$. The witness $(w_*,b_*)=((2/5,3/5),(-1/4,0))$ cancels an observed gap of $1/10$ with a correction of $-1/10$. The three analyses can agree at small radii if all feasible gaps keep the same sign. For example, here all three retain positive gaps at $r=0$. The analytic results can be checked against the repository's [unit tests](evidence/tests/test_frontier.py) and [validation outputs](evidence/validation/results.json).

## A separate counterfactual prediction error budget

Let $e=y^0-(z-b)^\top w$ be the difference between the treated unit's untreated outcome and the decontaminated synthetic comparison. Then the treatment effect is $\tau=\Delta(w,b)-e$. If every error $e\in[-q,q]$ is admitted independently of $w,b$, the sharp effect interval is $[L_d(r)-q,U_d(r)+q]$. Its endpoints use $e=q$ and $e=-q$, respectively. The full interval follows because adding the interval $[-q,q]$ to an interval gives every sum between the new endpoints.

For erasure, replace the test at radius zero by $L_d(0)\le q$ and $U_d(0)\ge -q$. If $L_d(0)>q$, the downward ratio is $[G(w)-q]/[(a^-)^\top w]$. If $U_d(0)<-q$, the upward ratio is $[-G(w)-q]/[(a^+)^\top w]$. The same transformation applies using a shifted treated outcome. Optimizing in this way keeps the in-sample allowance $d$ and the post-period prediction allowance $q$ distinct. Rolling pre-policy prediction errors supply descriptive values for $q$. The assumption that any chosen $q$ bounds the unobserved post-policy error is an additional modeling decision. [Application calibration](evidence/validation/README.md).

### Simultaneous validity at a fixed common spillover

Fix one spillover vector $b$ for all weights and let $L_b$ and $U_b$ be the minimum and maximum of $\Delta(w,b)$ over $\mathcal W_d$. A common candidate effect $\tau$ determines the same treated no-policy outcome $y^0=y-\tau$ for each comparison. For any particular $w$ the prediction-error restriction is $|\Delta(w,b)-\tau|\le q$. The set of effects satisfying that restriction for some admissible weight is the union $[L_b-q,U_b+q]$, using the connected range of $\Delta(w,b)$. Requiring it for every admissible weight gives the intersection $[U_b-q,L_b+q]$. When $U_b-q>L_b+q$ the simultaneous set is empty. This is infeasibility of the maintained restriction.

The reported comparison fixes the Vancouver panel, its near-optimal weight set and a common spillover vector at each of two values. The constant error budget isolates the effect of changing the quantifier over weights. Wei’s Assumption 3.1 imposes simultaneous validity over the full donor simplex and scales each weight’s allowance by its own pre-treatment fit. His framework projects the joint treatment and spillover compatibility set and also develops inference. The fixed-shift calculation here illustrates the quantifier difference in a simpler model. [Numerical comparison](evidence/validation/weight_quantifiers.csv) · [Wei, §§3.1 and 4](https://arxiv.org/html/2608.13466v1#S3.SS1)

## Interpretation and prior work

The bound is sharp for the specified observed panel and feasible set. A causal interpretation additionally requires some admissible weights to reconstruct the treated unit's no-policy post-window mean from the no-policy donor means, stable policy-free pre-window outcomes for fitting, and a spillover vector compatible with the box. Changes in the normalization or fit window change which weights qualify. Out-of-window errors and placebo windows diagnose extrapolation, while historical donor movements give a descriptive scale for possible magnitudes. None of these quantities identifies the spillover signs or provides a calibrated probability for the frontier. In the housing application, the outcome describes indexed new-home prices including land over the selected short window. The result is conditional on that outcome and design. [Statistics Canada historical table](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=1810005201)

SynthBounds computes the range across near-optimal weights under a relative squared-loss allowance. Koo and Guo develop inference for a weight-uncertainty estimand based on the point of the interval closest to zero. O’Riordan and Gilligan-Lee study donor screening and bound spillover bias when screening fails. Wei develops a broader partial-identification framework using fit-scaled validity bounds and restrictions on interference. This project uses additive minimax-fit slack and a specified directional spillover box to report a minimum erasure magnitude and an attaining pair at each fit allowance. [SynthBounds](https://github.com/apwheele/SynthBounds/blob/main/report.md) · [Weight uncertainty](https://arxiv.org/abs/2511.02632v3) · [Donor selection and spillover sensitivity](https://arxiv.org/html/2406.11399v1#S3.SS4.SSS3) · [Treatment effects under unknown interference](https://arxiv.org/abs/2608.13466)

Ferguson and Ross's constrained error-space analysis minimizes pre-treatment prediction error subject to exactly matching a post-treatment control outcome. Their metric reports the extra Euclidean pre-fit error as a ratio to the best pre-fit error. The zero-spillover crossing here uses the same constrained-fit idea with maximum absolute error and additive slack. Their placebos calibrate misspecification across control units. The Vancouver application reports descriptive rolling time placebos, a separate post-period error budget, and explicit directional spillover constraints. [Ferguson and Ross, §4.1 and Appendix C.1](https://arxiv.org/html/2012.15367v3#S4.SS1).

Cao and Dowd bound bias from missed spillovers at fitted comparison coefficients and plot the bound against the assumed spillover magnitude. Their California example interprets an intersection of the bias bound and a nonzero estimate as the smallest omitted spillover capable of explaining that estimate. The fixed-weight benchmark here uses the same threshold logic. The joint frontier considers named, directionally exposed donors and all near-optimal simplex weights at each absolute fit cap. [Cao and Dowd, §6.3 and Figure 5](https://arxiv.org/html/1902.07343v4#S6.SS3).
