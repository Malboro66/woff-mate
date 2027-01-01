# RPG Rank Order

Status: Lists checked by the maintainer on 2026-12-24

Owner: maintainer

Scope: which of two ranks is higher, used only to decide whether a `rank_changed` event is
a promotion. The lists are in `woff/rpg_ranks.py`. They hold exactly the pilot ranks of the
game's `*Ranks.txt` catalogues for base v1.38, with the game's spelling.

## Lists

From the lowest to the highest:

| Service | Order | Confidence |
|---|---|---|
| British RFC and RAF | Sergeant, 2nd Lieutenant, Lieutenant, Captain, Major | High |
| British RNAS | Flight Sub-Lieutenant, Flight Lieutenant, Flight Commander, Squadron Commander | High |
| French | Caporal, Sergent, Adjutant, Sous Lieutenant, Lieutenant, Capitaine | High |
| Belgian | Caporal, Sergent, Adjudant, Sous Lieutenant, 1.eme Lieutenant, Capitaine | High; added on 2027-01-01, not checked by the maintainer |
| German | Gefreiter, Unteroffizier, Vizefeldwebel, Feldwebel, Leutnant, Oberleutnant, Hauptmann = Rittmeister | High |
| German naval | Flugmaat, Oberflugmaat, Vizeflugmeister, Flugmeister, Oberflugmeister, Leutnant zur See, Oberleutnant zur See | Probable |
| American | 2nd Lieutenant, 1st Lieutenant, Captain, Major, Lt Colonel | High |

- **Rittmeister** is the cavalry name for a captain, so a change between it and Hauptmann
  is not a promotion.
- **Belgian:** the order of the French army, whose ranks these are. The spelling is the game's.
- **German naval:** no source that states the order of the five `Flug-` ranks was found.
  The list follows the general pattern of the navy, in which Maat, Obermaat,
  Vizefeldwebel, Feldwebel and the Deckoffizier ranks rise in this order.
- The tables of Over the Front and RAFweb show the order by position. They do not state it
  in words.

## Rules

- A change is a promotion only if one list holds both ranks and the second is higher.
- A rank outside the lists is never a promotion. The change is still recorded.
- Ranks that no single list holds together cannot be compared, so a change from an RNAS
  rank to an RAF rank is not a promotion.
- Names that several lists share, such as Lieutenant and Captain, have the same order in
  all of them, so the rule does not ask for the service.

## Sources

Read on 2026-12-24.

- British Army, RFC, RNAS and RAF: [Over the Front](https://www.overthefront.com/pages/british-army-navy-and-air-ranks-world-war-i)
  and [RAFweb](https://rafweb.org/Ranks-Uniform/Ranks5.htm)
- French: [Over the Front](https://www.overthefront.com/pages/french-army-and-navy-ranks-world-war-i)
- American: [Over the Front](https://www.overthefront.com/pages/american-army-and-navy-ranks-world-war-i)
- German Army: [jg1.org](https://jg1.org/richthofen/ranks) and
  [Wikipedia](https://en.wikipedia.org/wiki/Military_ranks_of_the_German_Empire), which also
  gives the general naval pattern
