# Salon Season: rough outline

Working outline for the world. Everything marked *(guess)* is a placeholder
to be replaced once the slice has been played. Design source:
[world design](../../docs/src/world-designs/salon-season.md).

## Built: first slice (#669)

| Beat | Block | What it writes to the record |
| --- | --- | --- |
| Arrival, rue Saint-Honoré | `season.arrival` | 40 livres |
| The fitting at Madeleine's | `season.fitting` | Royalist gown (crown +2) or patriote gown (rev +1, bourg +1): both mint **the invoice**, held by you *and* the landlord. Paying cash mints nothing |
| Mme d'Arcy's salon | `season.salon_one` | Hélène humiliates you. Pocket **her steward's letter**, or return it (crown +1) |
| Palais-Royal, the necklace | `season.salon_two` | Gossip dilemma: excess (rev +2), power (crown +2), silence (bourg +1) |
| Choosing a proxy | `season.suitor` | Lucien (rev +2) or the prince (crown +2) |
| Rent | `season.rent` | Pay 30 livres, or owe Garnier |
| Four years pass | `boundary.four_years` | Nothing. It prints the same wallet under two readings |
| Madeleine's case | `madeleine.case` (her episode) | Declared charge: present the invoice (release, exposes you) or don't (surveillance). Prince route: he won't present it, so forge or sandbag |
| Hélène's case | `helene.case` (her episode) | Concealed charge: present her letter and the examiner decides (Lucien: release; prince: surveillance), or don't (referral) |
| Coda | `committee.end` (once the session's docket is ruled) | Rulings, committed influence, suspicion |

**Proxy limits.** The proxy is also the examiner, whose discretion decides
excuses (and, next, whether a bad seal reads as forgery). Lucien won't forge. The prince won't present a paper that
names his cousin, your patron.

**Witnessed reversal.** A single necklace answer flips Hélène's fate. "Power"
earns more 1789 standing (influence 6 vs 4) and leaves 0 influence in 1793, so
her letter can't be presented and she is referred. "Excess" does the reverse
(test: `test_the_winning_salon_answer_costs_helene_her_life`).

## Next, in order (guesses)

1. **Make it hurt.** Rewrite Madeleine and Hélène so the flip lands. Content
   is the critical path. Right now the prose is scaffolding.
   - Madeleine's invoice must visibly name you.
   - Hélène should stay unpleasant at her hearing.
2. **Exposure as a cost.** Presenting the invoice should raise *your* taint
   or suspicion, not just spend influence. *(guess: +1 suspicion, plus a
   durable "named on Madeleine's invoice" fact for Thermidor)*
3. **The dossier as a document.** Show the file's version of four years
   before assembly, with one checkable discrepancy per case. *(guess: a block
   of prose per case, plus one "contradict the file" move later)*
4. **The gossip remark as evidence.** The necklace answer becomes a
   witnessed remark that Victoire holds. It is unused in this slice; it
   should first appear as a prosecution piece in a third case.
5. **Character-owned cases.** Done (Dec 5): both cases are the accused's own
   episodes, offered at a `committee_session` receiver. Next, add a third case
   as one actor plus one docket line.
6. **Challenge.** Prosecution witnesses hold their pieces, and the player
   spends committed influence to strike one. This needs custody scope.
7. **Spring 1794.** A second committee session under a new reading, run on
   the same record to show the flip twice.
8. **Thermidor.** Your case. NPC testimony from their own holdings. Waits for
   custody scope, refusals that show, and history as query (plan step 5).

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
