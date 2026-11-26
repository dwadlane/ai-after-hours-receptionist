# Brief: After-Hours Receptionist

Plain-English notes so you can explain the work on a call. All company details are sample data.

## The one-line pitch

When an Owner's office is closed and a customer calls with a broken garage door, most of them call the next company. This picks up, says what it is, takes the details, and hands the Owner a clean summary by morning.

## Key decisions and why

**It does not use a language model to write replies.**
A model can drift and quote a price or promise a time. Here a plain script decides every sentence. The voice layer only turns speech to text and back. For an Owner worried about "what if it says something wrong", this is the answer: it can only say what was written in advance.

**The logic has no voice code in it.**
Tests need no keys, no accounts and no phone. That is why I can say the rules are tested and the voice part is not.

**It says it is an AI assistant in the first message, before anything else is asked.**
Callers should never wonder. It also says so again if asked "are you a real person".

**No prices, ever.**
Any price question gets: I cannot quote, I wrote it down, the Owner will come back with a real number. The test suite scans every reply of every scripted call for money-like text.

**No made-up visit times.**
It cannot see a calendar. The only times it offers are ones the business gives it in the config, and it calls them requests, not bookings. If the list is empty it offers a callback only. The tests scan replies for any time that did not come from the config.

**Anything it does not know is written down.**
Unknown questions, price questions and timing questions all land in "Questions it could not answer" on the summary, so nothing is lost and nothing is guessed.

**Safety first.**
If the caller mentions someone hurt or trapped, gas, carbon monoxide, smoke, fire, trouble breathing or a break-in, it tells them to call the local emergency number before anything else and flags the summary.

**The summary is for a tired Owner.**
Caller, phone, address, what is wrong, whether it is urgent, what the caller chose, what is unanswered, and a short next-steps list. Urgent and safety items go first.

**The browser demo runs the same logic.**
The wording and matching rules sit in one JSON file used by both Python and the browser. A test runs 20 scripted callers through both and requires identical output. So what an Owner sees in the browser is what the phone version would do.

**No server, no cost.**
The demo is static files. Open `dist/index.html` from disk. No keys, no signups, nothing deployed.

**The page is labeled honestly.**
"Demo with sample data" shows at the top and in the footer, and the chat says it is a text simulation, not a real call. No clients, results or testimonials appear.

## What to say if asked

- *Does it work on a real phone line today?* Not yet. The voice adapter is written but has never been run. It needs a LiveKit Cloud project, which costs money once there is real use, so it is a next step once there is a client.
- *Can it book jobs?* It requests a time from a list the business supplies and the team confirms. Live calendar booking would be an add-on.
- *What is not yours?* The voice framework is LiveKit Agents (Apache 2.0). The conversation logic, rules, tests and the demo page are new in this repo.
- *What are the limits?* It matches keywords, so odd phrasing can be missed. When that happens it asks again, then moves on and marks the item "Not given" for the Owner. It is English only, and numbers spoken as words are not handled yet.

## Next step for a real client

Swap in their hours, callback promise and open request times in `sample_config.json`, tune the wording in `rules.json`, then trial the voice adapter with test calls before it goes near real customers.

Call to action for the page: the Free 15-Minute Call at https://gaps2gains.com/diagnosis.
