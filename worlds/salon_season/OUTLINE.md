# Salon Season: outline

What the world contains, beat by beat, and who is in it. Design source:
[world design](../../docs/src/world-designs/salon-season.md).

## Beats

| Beat | Block | What it writes to the record |
| --- | --- | --- |
| Arrival, rue Saint-Honoré | `season.arrival` | 40 livres |
| The fitting at Madeleine's | `season.fitting` | Royalist gown (crown +2) or patriote gown (rev +1, bourg +1): both put **the invoice**, which names your patron, in your hands *and* the landlord's. Paying cash leaves no paper |
| Mme d'Arcy's salon | `season.salon_one` | Hélène humiliates you. Pocket **her steward's letter**, or return it (crown +1) |
| Palais-Royal, the necklace | `season.salon_two` | Gossip dilemma: excess (rev +2), power (crown +2), silence (bourg +1) |
| Choosing a proxy | `season.suitor` | Lucien (rev +2) or the prince (crown +2) |
| Rent | `season.rent` | Pay 30 livres, or owe Garnier |
| Four years pass | `boundary.four_years` | Nothing. It prints the same wallet under two readings |
| The committee session | `committee.session` | Its reading (late 1793) and examiner (your proxy). The accused bring their cases here |
| Madeleine's case | `madeleine.case` (her episode) | Declared charge: present the invoice (release, exposes you) or don't (surveillance). Prince route: he won't present it, so forge or sandbag |
| Hélène's case | `helene.case` (her episode) | Concealed charge: present her letter and the examiner decides (Lucien: release; prince: surveillance), or don't (referral) |
| Coda | `committee.end` (once the session's docket is ruled) | Rulings, committed influence, suspicion |

**Proxy limits.** The proxy is also the examiner, whose discretion decides
excuses. Lucien won't forge, and he accepts a documented excuse. The prince
won't present a paper that names his cousin, your patron. These limits are data
on each suitor.

**Witnessed reversal.** A single necklace answer flips Hélène's fate. "Power"
earns more 1789 standing (influence 6 vs 4) and leaves 0 influence in 1793, so
her letter can't be presented and she is referred. "Excess" does the reverse
(test: `test_the_winning_salon_answer_costs_helene_her_life`).

## Next

The plan lives on [#669](https://github.com/derekmerck/storytangl/issues/669).
The next step is the content pass, so that the flip hurts as well as happens.

## Cast status

| Character | Slice | Later |
| --- | --- | --- |
| Madeleine | Fitting, case one | Uniforms, apprentices, Thermidor witness |
| Hélène | Salon humiliation, letter, case two | Unpleasant at her hearing; Thermidor? |
| Lucien | Proxy option; won't forge | Due process as a limit with a reason shown |
| The prince | Proxy option; protects the patron | Restoration gambit (NG+) |
| Victoire | Asks the necklace question; forges | Holds remarks; prints; Thermidor's copy |
| Garnier (landlord) | Holds the invoice copy | Creditor; "whose death would free you" |
| The patron | Named on the invoice | Vanished; the identity question |
| The bourgeois heir | Not in the slice | Third proxy *(guess: Spring 1794)* |
