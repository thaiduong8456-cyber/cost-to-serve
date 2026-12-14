# Method note: driver choice beats rate precision

A short note on the result that most often surprises people reading one of
these models for the first time.

## The finding

In the baseline run, the single largest source of uncertainty in the headline
figure is not a cost estimate. It is the answer to the question *what makes
picking expensive?*

| Picking driven by | Profit destroyed |
|---|---:|
| Units | £509k |
| Order lines (base) | £627k |
| Orders | £878k |

A £369k range, from one unresolved question. For comparison, being wrong about
the entire freight pool by ±15% — £2.35M of spend, the largest pool in the
model — moves the answer by £77k.

## Why it happens

A pool's size scales every customer's allocation by the same factor. Get the
freight pool 15% wrong and every customer's freight cost is 15% wrong; the
*ranking* is untouched and the loss-makers are still the loss-makers. The
headline moves only because the losses of the already-unprofitable deepen
slightly.

A driver change re-sorts the customer base. Switching picking from lines to
units moves cost from customers with many small lines to customers with few
large ones — which is precisely the axis that separates the long tail from the
national accounts. It does not scale the answer; it rebuilds it.

The same logic explains the quiet row at the bottom of the tornado. Moving the
far-zone freight factor from 1.8 to 2.8 swings the headline by only £17k,
because the pool is fixed: raising the factor for far-zone customers
mechanically lowers the rate applied to everyone. It reallocates blame. It
creates nothing.

## What follows for practice

**Spend the measurement budget on drivers, not on pools.** Pool costs come off
the ledger and are usually close to right. Driver choice is an unmeasured
judgement with no natural owner, and in this model it is worth more than every
pool estimate combined.

**Write the driver question down before the number.** "Is picking time driven
by lines or by units?" is answerable with a stopwatch and two weeks. "Is our
cost-to-serve model right?" is not answerable at all.

**Run the sensitivity before the presentation, not after the challenge.** The
first question from an operations director who disagrees with the answer will
be about a driver. Having already quantified what that disagreement is worth —
and being able to say the conclusion holds either way — is the difference
between a finding and an argument.

**Report the corner that hurts.** In this model, treating account management as
a fixed market-coverage cost rather than a customer cost takes £215k off the
figure. That is the most defensible objection available to anyone who dislikes
the conclusion, so it belongs in the deck, raised by us, with the answer that
the recommendation does not change.
