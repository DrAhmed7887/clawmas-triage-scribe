# MOCK triage guidelines (synthetic, for the ClawmasTriageScribe demo only)

> NOT a clinical document. Invented for a software demo. Never use for real patients.

Acuity scale used in this mock: 1 = immediate, 2 = emergent, 3 = urgent, 4 = less urgent, 5 = non-urgent.

## news2-escalation

Minimum acuity (numeric ceiling: the assigned level must be this number or LOWER) by NEWS2 band:

- band: low | max_acuity_number: 4 | response: routine observation, reassess per local policy
- band: low-medium | max_acuity_number: 3 | response: urgent clinician review of the single extreme parameter
- band: medium | max_acuity_number: 2 | response: emergent clinician assessment, continuous monitoring
- band: high | max_acuity_number: 1 | response: immediate resuscitation-capable team response

## chest_pain

- guideline_id: MOCK-CP-01
- default_acuity: 3
- red_flags: pain radiating to arm or jaw; diaphoresis; syncope; known coronary disease; pain at rest lasting more than 20 minutes
- recommended_actions: 12-lead ECG within 10 minutes; IV access; continuous cardiac monitoring if red flags present; analgesia per local protocol
- escalate_to_acuity_2_if: any red flag present

## shortness_of_breath

- guideline_id: MOCK-SOB-01
- default_acuity: 3
- red_flags: SpO2 below 94 percent; unable to speak full sentences; accessory muscle use; wheeze with silent chest
- recommended_actions: sit upright; pulse oximetry; supplemental oxygen to target saturation; chest X-ray; consider nebulised bronchodilator if wheeze
- escalate_to_acuity_2_if: any red flag present

## fever_suspected_infection

- guideline_id: MOCK-SEP-01
- default_acuity: 3
- red_flags: new confusion; systolic BP below 100; respiratory rate 22 or more; temperature 39.1 or more; immunosuppression
- recommended_actions: blood cultures and lactate; early broad-spectrum antibiotics per local protocol; IV fluids; senior review
- escalate_to_acuity_2_if: two or more red flags present

## abdominal_pain

- guideline_id: MOCK-ABD-01
- default_acuity: 3
- red_flags: rigid abdomen; pain out of proportion to exam; vomiting blood; pregnancy possible; age over 65 with new severe pain
- recommended_actions: analgesia; bloods including lipase; urine dip; pregnancy test where relevant; surgical review if peritonism
- escalate_to_acuity_2_if: any red flag present

## minor_injury

- guideline_id: MOCK-INJ-01
- default_acuity: 4
- red_flags: neurovascular compromise; open fracture; deformity; high-energy mechanism
- recommended_actions: analgesia; immobilise; X-ray per Ottawa-style rules; wound care
- escalate_to_acuity_2_if: any red flag present
