# Rank insignia

The Pilot Dossier shows the insignia of the pilot's current rank. Squadron shows that of each member: small on his card, and large on the page of a companion or a historical pilot. The drawings in `woff/assets/insignia` are original work made for WoFF Mate, approved by the maintainer on 2027-01-02, under the license of the repository. The pages below were only read for facts: no picture of theirs was copied. Those of uniform-reference.net and mundury-jarema.pl are all rights reserved, uniforminsignia.net states no license, and the British ones of Wikipedia are CC BY-SA 4.0.

The ranks that the game gives to pilots are drawn ([rpg-rank-order.md](architecture/rpg-rank-order.md)). The game gives no enlisted rank to an American pilot. Most other ranks of the historical pilots, from the `<Nation>Aces.txt` files and `Aces\Ranks`, have a drawing too; the last section has them.

| Service | Insignia | Source |
|---|---|---|
| Royal Flying Corps, officers | On the cuff: one, two or three stars for 2nd Lieutenant, Lieutenant and Captain, a crown for Major; one, one, two and three rings of braid | [Wikipedia](https://en.wikipedia.org/wiki/Royal_Flying_Corps), [Western Front Association](https://www.westernfrontassociation.com/world-war-i-articles/2008/may/first-world-war-british-army-badges-of-rank/) |
| Royal Flying Corps, Sergeant | Three chevrons below a four-bladed propeller | [Wikipedia](https://en.wikipedia.org/wiki/Royal_Flying_Corps) |
| Royal Naval Air Service | The stripes of the navy below an eagle, and stars for the higher appointments | [uniform-reference.net](https://uniform-reference.net/insignia/rn/rnas_ww1_ranks_officer_1.html), [Wikipedia](https://en.wikipedia.org/wiki/Royal_Naval_Air_Service) |
| United States | Gold bar, silver bar, two silver bars, gold oak leaf, silver oak leaf, from 2nd Lieutenant to Lt Colonel | [Wikipedia](https://en.wikipedia.org/wiki/United_States_Army_officer_rank_insignia) |
| France | On the sleeve of the horizon blue uniform of 1915: two dark blue bars for Caporal, a gold one for Sergent, a silver one with a red line for Adjudant, and one, two or three narrow gold ones for the officers | [uniforminsignia.net](https://www.uniforminsignia.net/france-third-republic/army/french-armed-forces-1914-1918/) |
| Belgium | On the khaki uniform: two red bars for Caporal, a gold knot with two lines for Sergent, a silver star for Adjudant, one and two gold stars for Sous Lieutenant and 1.eme Lieutenant, two gold and one silver for Capitaine | [uniforminsignia.net](https://www.uniforminsignia.net/belgium/army/belgian-army-1916-1935/), [its colors of the branches](https://www.uniforminsignia.net/belgium/army/belgian-army-1916-1935-branch-weapon-colors/) |
| German Army, other ranks | On the field-grey uniform: a collar button for Gefreiter; braid on collar and cuff for Unteroffizier; the two and the sword knot for Vizefeldwebel; a second ring of braid on the cuff for Feldwebel | [Wikipedia](https://en.wikipedia.org/wiki/Military_ranks_of_the_German_Empire), [mundury-jarema.pl](https://mundury-jarema.pl/imperial-german-army-ranks/) |
| German Army, officers | The silver shoulder board: without a star for Leutnant, one for Oberleutnant, two for Hauptmann and Rittmeister | The same |
| German Navy | The crown and one or two stripes on the cuff for Leutnant and Oberleutnant zur See; anchors, with or without the crown, for the others | [Wikipedia](https://en.wikipedia.org/wiki/Military_ranks_of_the_German_Empire) |

## Choices and gaps

- **Stars of the RNAS:** they were introduced in June 1917; the day is not known, so the 1st is used. A career without any date has the stars. Before it, a Flight Commander has the two stripes of a Flight Lieutenant, and a Squadron Commander two and a half stripes. The source names no Flight Commander before that month, so his stripes are inferred.
- **Squadron Commander after June 1917:** one of eight years' seniority kept two and a half stripes without stars. The game does not give the seniority, so every one has the two stars.
- **Royal Air Force:** the game keeps the army ranks after 1 April 1918, and the drawing stays that of the RFC.
- **2nd Lieutenant of the United States:** the gold bar dates from 1917. The drawing does not change with the day.
- **Lt Colonel and Captain of the United States:** the source does not describe those of 1917 and 1918 directly; the drawings follow its earlier history and the later pattern.
- **France before the horizon blue:** the earlier dark uniforms had other bars by branch. The drawing does not change with the day. "Adjutant" is the game's spelling.
- **The five `Flug-` ranks of the German Navy:** no source that shows their insignia was found. They have those of Maat, Obermaat, Vizefeldwebel, Deckoffizier and Oberdeckoffizier. This is a choice: Flugmeister and Oberflugmeister are formed like the titles of the Deckoffiziere, such as Steuermann and Obersteuermann, but the order of [rpg-rank-order.md](architecture/rpg-rank-order.md) would also allow Feldwebel for Flugmeister. The first three are sleeve patches and the last two shoulder straps.
- **German shoulder boards** have no device of the flying troops and no unit number, and the black thread is that of Prussia, also for Bavarians.
- **Belgium:** the source covers the khaki uniform from 1916 to 1935 and shows no colors for the aviation, so the stars are drawn on the plain collar of the coat. The silver star of Capitaine rests on this source alone. The drawing does not change with the day. "1.eme Lieutenant" is the game's spelling.

## Historical pilots

The files of the aces write some ranks in other ways. These have the drawing of the same rank: Second Lieutenant; First Lieutenant, Lieutenant and Lieutenant Colonel of the United States; Brigadier (a Caporal of the mounted branches), Marechal-des-Logis (their Sergent) and Adjudant; any German rank followed by "d R" or "d L", of the reserve and the Landwehr; Flugobermaat; and "Oberleutenant", a misspelling.

| Rank | Insignia | Source |
|---|---|---|
| Flight Sergeant | Three chevrons, a four-bladed propeller and a crown | [Wikipedia](https://en.wikipedia.org/wiki/Flight_sergeant) |
| British Lieutenant Colonel and Colonel | A crown with one star and three rings of braid, a crown with two stars and four rings | [Western Front Association](https://www.westernfrontassociation.com/world-war-i-articles/2008/may/first-world-war-british-army-badges-of-rank/) |
| German Sergeant | As a Vizefeldwebel, without the sword knot | [mundury-jarema.pl](https://mundury-jarema.pl/imperial-german-army-ranks/) |
| Offizierstellvertreter | A cloth shoulder strap with a border of braid | No readable source found |
| Adjudant-Chef, Aspirant | A gold bar with a red line; a narrow gold bar with two dark blue breaks | No readable source found |
| Chef de Bataillon, Chef d'Escadron | Four narrow gold bars | No readable source found |

- **Lieutenant of the United States:** the file also has "2nd Lieutenant", so "Lieutenant" is read as the 1st. This is inferred.
- **Without a drawing:** Brigadier-General, Major-General, Wing Commander, First Lieutenant among the British; "2nd Lieutenant" and "Captain" among the French, which may be American ranks; Soldat; Feldwebelleutnant, Flieger, Flugobermatrose and "KuK Hauptmann", who is Austrian. Together they are 22 of the pilots in the files. Only the name of the rank appears.
- **The rank of an ace** is the one dated for that day when the game has it, and otherwise the one for the whole war, which may be later.
- **Nobody else has a rank:** the game gives none to the ground crew, nor to the men known only from the formations of the flights.
