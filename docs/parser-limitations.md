# Parser limitations

The extractor in `app/parser.py` is a deterministic clause matcher. It is not a speech model and not a general Hindi, Marathi, or English understanding system. If a clause does not match the vocabulary below, it is stored as unclassified text. The original transcript is always kept. The parser does not assign a speech-recognition confidence score, and it does not convert quantities into another unit.

## What the browser does

Microphone capture, speech-to-text, and text-to-speech stay in the browser. This parser only sees the text the browser already recognised.

## Clause splitting

Clauses are split on `.`, `!`, `?`, `;`, `।`, commas, and the conjunctions `and`, `but`, `aur`, `aani`, `ani`, `par`, `pan`, `और`, `आणि`, `पण`, `परंतु`, and `लेकिन`.

`or` is not a splitter, so "one or two glasses" stays one amount. A sentence such as "khichdi or rice" can therefore stay one clause and be read as one meal. A clause that is only a name or pronoun, such as "Asha tai" by itself, is not stored as its own observation. The full transcript still is.

## Negation

Negation is decided per clause after the split, not for the whole utterance. These tokens mark a clause as negative: `did not`, `didn't`, `does not`, `doesn't`, `do not`, `don't`, `not`, `no`, `never`, `without`, `nahi`, `nahin`, `naahi`, `नहीं`, `नाही`, `नही`.

"She ate khichdi and did not drink water" records a meal and an explicit absence of water. "not only" is treated as not negated. The matcher does not understand double negatives or a negation that applies to only one noun inside an unsplit clause ("she ate khichdi not rice" with no comma or conjunction can be marked negative as a whole).

## Categories

A category is recorded only when the clause has a supported verb, or a supported item together with an amount. A bare mention of "khichdi" or "paani", with no verb and no amount, stays unclassified. "Finished" or "had" counts as a meal or drink only when a listed food or fluid is in the same clause, so "she finished her lunch" is a meal and "she finished walking" is not. "Food" and "khana" are meal items. A drink with no amount, such as "he drank water", stays a fluid observation with no quantity. The matcher does not invent a glass, cup, or millilitre.

Pronouns (`he`, `she`, `her`, `him`, `they`) are ignored as identity. They do not choose a patient. The handover already names the patient who was selected.

A clause that is a question (`did she drink water?`, and the same shape with `does`, `do`, `has`, `kya`, `kaay`, or `kay`) is kept with reason `question_not_recorded`. It is not intake. A leading `did not` is a negation, not a question, so "she did not eat" is an explicit negative meal.

A clause that starts with `give`, `offer`, `serve`, `feed`, `remind`, `do not`, or `don't`, or that says `later`, `will`, `going to`, `baad mein`, or `nantar`, is kept with reason `instruction_not_recorded`. "Give her water later" is not a recorded drink. "She slept tonight" can still be rest, because `tonight` alone is not treated as a plan.

Bathroom counts spoken as `once`, `twice`, `thrice`, or `two times` are kept as the visit quantity. They are not converted to a number. Walking toward a bathroom, without a visit or toileting word, stays mobility.

| Category | What counts |
| --- | --- |
| Meals | Verbs such as ate, eat, khayi, khaya, khalli, खाई, खाल्ली. Items such as khichdi, dal, rice, roti, upma, lunch, breakfast. Amounts such as half a bowl, a small bowl, aadhi katori, ardhi vati, आधी कटोरी, अर्धी वाटी. |
| Fluids | Verbs such as drank, drink, piya, pyalya, पिया, प्यायला. Items such as water, paani, pani, पानी, पाणी, juice, milk, tea, chai, lassi. Amounts such as one glass, two glasses, ek glass, एक गिलास, एक ग्लास, four cups. |
| Rest/sleep | sleep, slept, rest, rested, nap, neend, zop, नींद, झोप. A duration is kept when it is an hour phrase such as "one hour", "ek ghanta", or "एक तास". |
| Bathroom visits | Explicit visit or toileting words only: use, used, went, go, urine, stool, motion, potty, latrine, susu, peshab, and the listed Devanagari toileting words. |
| Mobility | walk, walking, support, wheelchair, madad, chalte, सपोर्ट, जाते वक्त, and help or support while going toward a place. |
| Other | A small set of non-clinical remarks such as tired, pain, crying, and thak, and only when no category above matched. |

"Needed support walking to the bathroom" and "bathroom jaate waqt support laga" are mobility. They are not evidence that a bathroom visit happened. "She went to the bathroom" and "she did not use the bathroom" are bathroom observations. The second is explicitly negative.

## Amounts

The matched words are stored as text. There is no table that turns "one glass", "aadhi katori", "ardhi vati", or "एक गिलास" into millilitres, grams, or a bare number. "one or two", "ek ya do", and "एक या दो" are flagged as an unresolved amount. The draft cannot be confirmed until someone states a single amount or says they do not know. The unknown phrase is kept and is not replaced with a guessed value.

## Wording that is kept but not interpreted

- A clause that starts with `if`, `agar`, `yadi`, `jar`, `अगर`, or `जर` is unclassified as a conditional (`conditional_not_recorded`). It is not stored as something that happened.
- Questions and future instructions are unclassified as `question_not_recorded` or `instruction_not_recorded`. The desk shows those under Needs clarification.
- Tablet, medicine, dose, diagnosis, BP, blood pressure, sugar, dawai, and the listed Devanagari medicine words are unclassified as `clinical_language_not_interpreted`. They are not recorded as administered medication or as a diagnosis.
- Any other unrecognised clause is unclassified with reason `unrecognised_wording` and its original wording. It is not dropped.

## Fixtures the matcher is tested against

English:

> She ate half a bowl of khichdi, drank one glass of water, did not sleep in the afternoon, and needed support walking to the bathroom.

Meals: half a bowl of khichdi. Fluids: one glass of water. Rest/sleep: explicitly did not happen. Mobility: support while walking. Bathroom: not recorded.

Romanised Hindi:

> Asha tai ne aadhi katori khichdi khayi, paani ek glass piya, dopahar ko neend nahi hui, aur bathroom jaate waqt support laga.

Same four categories. The amount stays "aadhi katori" and "ek glass". The bathroom phrase is mobility.

Romanised Marathi:

> Asha tai ni ardhi vati khichdi khalli, ek glass pani pyalya, dupari zop nahi zali.

Meals, fluids, and rest/sleep only. Bathroom and mobility are not recorded because the sentence does not say them.

Devanagari Hindi:

> आशा ताई ने आधी कटोरी खिचड़ी खाई, पानी एक गिलास पिया, दोपहर को नींद नहीं हुई, और बाथरूम जाते वक्त सपोर्ट लगा।

Devanagari Marathi:

> आशा ताईंनी अर्धी वाटी खिचडी खाल्ली, एक ग्लास पाणी प्यायला, दुपारी झोप नाही झाली.

Other Romanised spellings in the word lists include khichadi, aadha, adhi, ardha, nahin, dopehar, pyala, and zopali. Spellings outside those lists are not inferred.

## What this parser will miss

- Free word order, sarcasm, reported speech, and dialects or transliterations that are not in the lists.
- A negation whose scope is smaller than the clause, and double negatives.
- Indirect bathroom descriptions that never use a visit or toileting word.
- Amounts written as digits ("250 ml", "2 glasses" with a numeral) are not in the quantity list. They stay inside the source wording if the rest of the clause matches, or in unclassified text if it does not. They are never converted.
- Clinical measurements are not interpreted, even when a number is present.
- The matcher does not decide between two caregivers' memories and does not fill a category the attendant did not mention.
