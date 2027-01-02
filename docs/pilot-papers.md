# The pilot's papers

What the Pilot Dossier shows about the birth of the pilot, the document that made him one and his biography, and where each comes from.

## What each nation gave

| Nation | Document | What the dossier suggests |
|---|---|---|
| France | Military pilot's brevet, numbered in one sequence | Day and number |
| Britain, until May 1916, and the RNAS | Royal Aero Club certificate, numbered in one sequence | Day, and a number between June 1915 and December 1916 |
| Britain, officers of the RFC | Graduation certificate, numbered in one sequence | Day, and a number until June 1917. From April 1918 it is called the RAF graduation certificate. |
| Britain, sergeants | Flying certificate, with numbers of its own | Day. Only one number is known (175, 7 April 1917). |
| Germany | Pilot's badge. The one award document seen has no number. | Month |
| Belgium | Military pilot's brevet. Three biographies date it and give no number. | Month |
| United States | Reserve Military Aviator, a rating that exists since 3 June 1917. No number found. | Month |

Where no number is known, none is invented. The player can write one.

## How the suggestion is made

- The game tells only the day on which the pilot joined his squadron. The document is dated 75 to 105 days before it. In five French biographies the interval was 57 to 136 days. For the RFC certificate it is 28 to 42 days: two biographies give 34 days (Birkbeck) and "June to July 1916" (Norton).
- The number is worked out between the two known documents on either side of that day. With each French brevet hidden in turn, the result missed by 22 numbers in half of the cases; from June 1918 it can miss by more than a thousand. The British series have few points and are less exact.
- When the player writes another date, the suggested number becomes the one of that date, in the same register, or none when no number is known for it.
- The days are drawn from the identifier of the career, so a career gets the same paper at every reading. The rank used is the first one recorded, so a promotion does not change it. Changing the tables of `woff/pilot_papers.py` changes the suggestions of the careers whose player wrote no number.
- The pilot is fictional, so his number may be that of a real one.

## What is stored

Only what the player writes, in the table `pilot_papers` (schema 3.20). A number or a date that is still the suggestion is stored as absent; one that the player cleared is stored as empty. The kingdom of a German pilot (schema 3.22) is stored only when it is not the suggested one. No import reads or writes the table, and the squadron story never reads it. A text that was not saved is kept while the window is open, and every page says when a save failed.

## Badge and papers

The Pilot Dossier shows the badge of the pilot and his paper, filled in with his name, his birth, the date and the number. WoFF Mate gives them; the simulator has none. What is not known stays blank, and a date that cannot be read as one is not written. The maintainer supplied the pictures and approved their use on 2026-12-31.

| Pilot | Badge | Paper |
|---|---|---|
| France | Metal badge, on a career that has reached September 1916 ([source](http://insignaero.waibe.fr/article-51--pilotes-d-aeronefs-ou-de-dirigeables.html)) | Military brevet |
| Belgium | Wings. No proof was found that they existed during the war. | Booklet of the aero club, with the pilot's photo |
| United States | Wings, on a career that has reached August 1917 ([source](https://www.airandspaceforces.com/article/0191wings/)) | Booklet of the Aero Club of America, with the pilot's photo. The date is that of his military rating. |
| Germany, army | Prussian, or Bavarian when his first squadron is Bavarian: a small b after its number, or Jasta 16, 23, 32, 34, 35 and 76 to 80. The player can choose the other one. | The Prussian certificate for both. The maintainer found no source for a Bavarian one. |
| Germany, navy | Naval badge | None: the certificate is the army's |
| RFC | Wings | Letter of the Royal Aero Club, for those with its certificate; then, for an officer, the graduation certificate of the Central Flying School. It has his rank when he came; his regiment stays blank, and neither "long" nor "short" is struck out. The form was printed in September 1916 and May 1917, so that of the summer of 1916 may have looked different. A sergeant has none: the form is for officers. |
| RNAS | Eagle | Letter of the Royal Aero Club |
| RAF: an RFC pilot trained from April 1918, or an RNAS pilot who joined his squadron from then on | Badge of the RAF, a cap badge, as the maintainer chose | That of his service: none, or for the RNAS the letter |

A companion who is a pilot has the same two on his page in Squadron, with his name, birth date and birthplace. The game does not say when he came or what his certificate was: he gets what a pilot who joined on the day of the career's own pilot would have, and the date and the number stay blank. An observer has none, nor a man whose seat is not known yet, and neither has a historical pilot, about whom nothing is invented: only his [dated medals](ace-medals.md) are shown.

The flights of the RNAS that defended Britain, such as Yarmouth, hold army ranks in the game, so the name of the unit tells their service.

The badge follows the service in which the pilot began: neither a transfer nor a promotion changes it. The game does not tell Bavarians from Prussians, and men of one kingdom also served in units of the other, so the page that changes the papers lets the player choose. The photo is the one chosen in the game and is read from its folder.

## Documents behind the numbers

A number that stands for two documents of one day is their middle; the numbers in parentheses are the real ones.

### France

| Day | Number | Holder | Source |
|---|---|---|---|
| 1914-04-03 | 453 | Battesti | https://en.wikipedia.org/wiki/Fran%C3%A7ois_Battesti |
| 1915-02-27 | 700 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1915-04-21 | 846 | Sayaret | https://s7a6a4393a0324a30.jimcontent.com/download/version/1530475881/module/7012045151/name/AS%20DE%20GUERRE%20CALM%202%20(1).pdf |
| 1915-05-24 | 968 | Guiguet | https://s7a6a4393a0324a30.jimcontent.com/download/version/1530475881/module/7012045151/name/AS%20DE%20GUERRE%20CALM%202%20(1).pdf |
| 1915-06-08 | 1165 | Chainat | https://en.wikipedia.org/wiki/Andr%C3%A9_Julien_Chainat |
| 1915-08-31 | 1481 | Vialet | https://s7a6a4393a0324a30.jimcontent.com/download/version/1530475881/module/7012045151/name/AS%20DE%20GUERRE%20CALM%202%20(1).pdf |
| 1915-11-28 | 2018 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1915-12-14 | 2078 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1916-01-20 | 2289 | Daladier | https://en.wikipedia.org/wiki/Gustave_Daladier |
| 1916-03-06 | 2827 | Sauvage | https://s7a6a4393a0324a30.jimcontent.com/download/version/1530475881/module/7012045151/name/AS%20DE%20GUERRE%20CALM%202%20(1).pdf |
| 1916-03-17 | 2996 |  (2995),  (2997) | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1916-05-19 | 3462 | Sardier | https://s7a6a4393a0324a30.jimcontent.com/download/version/1530475881/module/7012045151/name/AS%20DE%20GUERRE%20CALM%202%20(1).pdf |
| 1916-07-12 | 3907 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1916-08-08 | 4190 | Cordonnier | https://www.as14-18.net/Cordonnier |
| 1916-08-20 | 4267 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1916-09-23 | 4584 | Demeuldre | https://www.as14-18.net/Demeuldre |
| 1916-10-11 | 4741 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1916-11-23 | 4960 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1916-12-15 | 5041 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1917-01-26 | 5254 | Waddington | https://s7a6a4393a0324a30.jimcontent.com/download/version/1530475881/module/7012045151/name/AS%20DE%20GUERRE%20CALM%202%20(1).pdf |
| 1917-02-28 | 5484 | Baux | https://s7a6a4393a0324a30.jimcontent.com/download/version/1530475881/module/7012045151/name/AS%20DE%20GUERRE%20CALM%202%20(1).pdf |
| 1917-03-18 | 5726 | Berthelot (5703),  (5749) | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm<br>https://en.wikipedia.org/wiki/Armond_J._Berthelot |
| 1917-04-13 | 5922 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1917-05-09 | 6294 | Montange | https://s7a6a4393a0324a30.jimcontent.com/download/version/1530475881/module/7012045151/name/AS%20DE%20GUERRE%20CALM%202%20(1).pdf |
| 1917-05-21 | 6474 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1917-06-09 | 6889 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1917-07-09 | 7370 | Bizot | https://en.wikipedia.org/wiki/Maurice_Bizot |
| 1917-08-17 | 7961 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1917-09-11 | 8536 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1917-09-26 | 8938 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1917-10-10 | 9286 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1917-10-24 | 9514 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1917-11-10 | 9824 | Blanc | https://fr.geneawiki.com/images/9/93/Les-aviateurs-du-departement-de-l-isere.pdf |
| 1917-12-25 | 10677 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1918-02-12 | 11519 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1918-03-06 | 11911 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1918-03-24 | 12509 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1918-05-14 | 13338 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1918-06-24 | 14191 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |
| 1918-09-10 | 15829 | Ville | https://fr.geneawiki.com/images/9/93/Les-aviateurs-du-departement-de-l-isere.pdf |
| 1918-10-30 | 16802 |  | http://albindenis.free.fr/Site_escadrille/Brevets_papier.htm |

### Royal Aero Club

| Day | Number | Holder | Source |
|---|---|---|---|
| 1915-06-04 | 1304 | Franchomme | https://www.vieillestiges.be/files/memorials/MABFranchomme_FR.pdf |
| 1915-10-08 | 1869 | De Meulemeester (belga) | https://www.vieillestiges.be/files/memorials/MABDeMeulemeester-NL.pdf |
| 1916-01-16 | 2287 | De Launoit (belga) (2284), van Roggen (belga) (2290) | https://www.gracesguide.co.uk/1916_Aviators_Certificates_-_UK |
| 1916-03-09 | 2551 | Jardine | https://www.spink.com/lot/23001000396 |
| 1916-04-16 | 2745 | McCudden | https://theaerodrome.com/aces/england/mccudden1.php |
| 1916-06-21 | 3109 | Benbow | https://theaerodrome.com/aces/england/benbow.php |
| 1916-11-28 | 3895 | Mannock | https://theaerodrome.com/aces/england/mannock.php |
| 1916-12-06 | 3950 | Dickey (RNAS) | https://www.noonans.co.uk/auctions/calendar/265/catalogue/226160/?specialcollectionpart_id=161 |

### Royal Flying Corps

| Day | Number | Holder | Source |
|---|---|---|---|
| 1916-05-18 | 1255 | Jardine | https://www.spink.com/lot/23001000396 |
| 1916-06-23 | 1516 | Norton | https://www.dcmmedals.co.uk/product/a-superb-and-rare-flying-officers-mc-bar-dfc-group-to-wing-commander-j-h-norton-who-served-under-lawrence-of-arabia-with-a-large-archive-of-original-documents/ |
| 1917-06-26 | 5321 | Arkell | https://www.raf.mod.uk/what-we-do/centre-for-air-and-space-power-studies/aspr/apr-vol7-iss2-6-pdf/ |
