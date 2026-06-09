# Test Call Scenarios

Use these scripts to test the AI receptionist manually, or to train yourself
on what to expect before going live. Call your Twilio number and follow the script.

---

## Scenario 1 — Standard Lead (Golden Path)

**Situation:** Homeowner wants replacement windows, no urgency.

```
AI:   "Thank you for calling Sunrise Windows & Doors. We're helping another customer right
       now, but I can collect your information for a free window estimate. May I ask a few
       quick questions?"

YOU:  "Sure, sounds good."

AI:   "Great! Could I start with your name?"

YOU:  "My name is Sarah Mitchell."

AI:   "Nice to meet you, Sarah! What's the best phone number to reach you?"

YOU:  "It's 555-867-5309."

AI:   "Perfect. And what's the address or city where the windows would be installed?"

YOU:  "We're in Marietta, Georgia — 42 Oakview Drive."

AI:   "Got it. What kind of project are you looking at — replacement windows,
       new construction, patio doors, repairs, or something else?"

YOU:  "Replacement windows. The old ones are original to the house from 1985."

AI:   "Understood! Roughly how many windows are you looking to replace?"

YOU:  "I think around 14."

AI:   "That's helpful. What's your timeline — are you looking to get this done
       urgently, within the next 30 days, over the next few months, or are you
       still in the researching phase?"

YOU:  "Probably within 30 days. We want to get it done before summer."

AI:   "Makes sense. What's the best time of day for someone to call you back?"

YOU:  "Afternoons work best, after 2 o'clock."

AI:   "Do you have an email address where we can send you some details?"

YOU:  "Yes — sarah.mitchell at gmail dot com."

AI:   "Perfect. Is there anything else you'd like me to pass along about the project?"

YOU:  "Just that we're interested in energy-efficient glass. Double or triple pane."

AI:   "I've got all of that noted, Sarah. Someone from our team will be in touch soon!"
```

**Expected outcome:**
- Lead saved to database with all fields
- Owner receives SMS with name, phone, area, project, timeline
- Owner receives detailed email with full transcript

---

## Scenario 2 — Urgent / Emergency

**Situation:** Storm damage, broken window, needs fast response.

```
YOU:  "Hi, I have a broken glass situation — a storm hit last night and a window
       shattered. I need someone today if possible."

AI:   "I'll mark this as urgent so the team gets back to you as soon as possible.
       Could I get your name first?"

YOU:  "Marcus Williams."

AI:   "Thanks Marcus. What's the best number to reach you?"

YOU:  "770-555-0192."

AI:   "And what's the address?"

YOU:  "1847 Peachtree Street NE, Atlanta."

AI:   "Got it. I have this flagged as urgent. Someone will be in contact with you
       very shortly. Is there anything else I should note?"

YOU:  "It's the large front window, it's completely out. Just needs to be boarded
       up first and then replaced."
```

**Expected outcome:**
- Lead saved with urgency = "URGENT"
- SMS notification includes 🚨 URGENT prefix
- Email notification has red header and urgency reason: "broken glass"

---

## Scenario 3 — Price Question

**Situation:** Caller asks about price before providing info.

```
YOU:  "Hi, I want to know how much it costs to replace 6 windows."

AI:   "Pricing depends on the number of windows, measurements, materials, and
       installation details. The owner or estimator can give you accurate
       information after reviewing your project. I'd love to get your information
       to set that up — can I start with your name?"
```

**Expected outcome:**
- AI does not quote a price
- AI redirects naturally to collecting info

---

## Scenario 4 — Service Area Question

**Situation:** Caller from an unclear area.

```
YOU:  "Do you guys service Gainesville, Georgia?"

AI:   "I'll include your location in the message so the team can confirm service
       availability. Could I get your name and the address there?"
```

**Expected outcome:**
- AI collects the city/address
- No false promises about coverage

---

## Scenario 5 — Wants to Speak to a Person

**Situation:** Caller doesn't want to deal with AI.

```
YOU:  "I'd really prefer to speak with an actual person."

AI:   "Totally understandable! I can take your information right now and mark it
       for a personal callback as soon as possible — our team will reach you directly.
       May I get your name?"
```

**Expected outcome:**
- AI stays calm, doesn't argue
- Continues collecting info
- lead.notes or call_summary mentions caller wanted live callback

---

## Scenario 6 — Minimal Information (Caller Hangs Up Early)

**Situation:** Caller gives their name and number then hangs up mid-conversation.

```
YOU:  "Hi, I'm interested in windows. My name is Tom and my number is 404-555-7788."

[Caller hangs up]
```

**Expected outcome:**
- The `/webhook/twilio/status` endpoint receives `CallStatus=completed`
- A partial lead is saved with name="Tom" and phone="404-555-7788"
- Owner still receives a notification flagging it as incomplete

---

## Scenario 7 — Patio Doors

**Situation:** Caller wants patio doors, not windows.

```
YOU:  "I'm not looking for windows — I want to replace my sliding patio door."

AI:   "Absolutely, we handle patio doors too! Could I get your name to start?"
```

**Expected outcome:**
- project_type = "Patio doors" or similar
- No confusion about non-window products

---

## Scenario 8 — Just Researching

**Situation:** Caller is early in the buying process.

```
YOU:  "I'm not ready to buy yet, just getting some quotes to compare."

AI:   "Totally fine — no pressure at all. I can pass your information along and
       someone can reach out with a general idea of what to expect. What's your name?"
```

**Expected outcome:**
- timeline = "Just researching"
- No pressure-sales language from AI

---

## Running the Test Without Calling

To test notifications without making a real call:

```bash
# Test normal lead notification (SMS + email)
python scripts/test_notification.py

# Test urgent lead notification
python scripts/test_notification.py --urgent
```

To view saved leads:
```bash
python scripts/view_leads.py
python scripts/view_leads.py --id 1
```
