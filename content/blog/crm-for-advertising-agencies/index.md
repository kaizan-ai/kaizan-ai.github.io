---
title: "CRM Advertising for Agencies: What to Track Beyond Deals"
date: 2026-11-10
date_modified: 2026-12-02
author: James Caples
category: POV
topic: client-software
excerpt: An agency CRM needs five objects beyond deals: client, brand, campaign, stakeholder and renewal. See the fields to track and how to build it.
cover: crm-for-advertising-agencies-entity-diagram.png
draft: false
tags: [crm, advertising agencies, salesforce, hubspot, renewals, stakeholder mapping]
---

A standard CRM assumes one deal closes one account. An advertising agency account rarely works that way: one client can own several brands, each brand runs its own campaigns, and each campaign carries its own stakeholders and renewal date.

This guide sets out the five objects an agency CRM needs beyond the standard account, contact and deal: client, brand, campaign, stakeholder and renewal. It covers the fields that belong to each, the fields that matter most around a renewal, how to build the model in Salesforce or HubSpot, and what still won't fit in a CRM no matter how it's configured. For the wider picture, start with [CRM for service businesses](https://kaizan.ai/blog/client-software/crm-for-service-businesses/).

## Why the standard CRM data model breaks for advertising agencies

Every CRM, out of the box, is built around three objects: an Account (the company), a Contact (a person at that company), and a Deal or Opportunity (what's being sold, with one owner and one close date). That model holds up fine for a business selling one product to one buyer on one timeline.

It doesn't hold up for an advertising agency, because the "account" is rarely one company making one decision. A single client, a CPG group or an automotive manufacturer, say, can run five or six brands through the same agency at once. Each brand has its own P&L, its own marketing lead, its own approval chain, and a renewal date that has nothing to do with the others. Force that client into a single Account record and one of two things happens. Either every brand's activity gets logged against one bloated record that no report can cleanly split apart, or each brand gets its own disconnected Account with no link back to the parent, so nobody above account-director level can see what the client is actually worth.

This isn't theoretical. We've watched it happen inside a real account-management setup at a full-service advertising and marketing agency. The default assumption, that the CRM would group client communications and client information by email domain into one client folder, broke the moment a client ran several business units off the same domain. Data from one division bled into another's reporting, and the team had to manually rebuild parent-and-child folder structures and re-map stakeholder lists division by division before leadership could trust the numbers again, because accurate contact details and account structure are what make contact management work. The same problem resurfaced with a second multi-division client a few months later.

The fix isn't a better CRM. It's a different data model sitting inside the one the agency already has.

## The five objects an agency CRM actually needs

A CRM system stops being useful the moment it only has room for three objects. An advertising agency needs five, each with its own owner and its own fields.

**Client.** The commercial entity that holds the master contract. This is the name on the agency's own revenue report and the logo in a case study. It's the parent record everything else rolls up to, supporting client data and client relationships across the account.

**Brand.** The business unit the agency is actually briefed by, day to day. A client with one product line has one brand. A client with a portfolio can have a dozen, each run by a different internal marketing lead.

**Campaign.** One brief, one flight, one deliverable set, with its own start and end date. A single brand can run several campaigns in parallel, across different channels, at different stages of production.

**Stakeholder.** A named person tagged to a brand, a campaign, or both, with a role: decision-maker, day-to-day contact, procurement, legal or compliance, finance, executive sponsor, or the person in direct contact on client communications tied to that brand or campaign. One stakeholder can sit across several brands when their role spans the account.

**Renewal.** The commercial event itself: the date, the named owner, the contract it sits under, and the probability of it closing. A renewal usually attaches to the client's master contract, but a brand with its own statement of work needs its own renewal record, because its clock runs on a different date.

![Entity diagram showing how a Client holds many Brands, each Brand runs many Campaigns, Stakeholders are tagged across Brands and Campaigns, and Renewals attach to a Client or Brand contract.](crm-for-advertising-agencies-entity-diagram.png)

| Object | Sits under | Relationship | A field this object needs that the others don't |
| --- | --- | --- | --- |
| Client | — | has many Brands | Master contract end date |
| Brand | Client | has many Campaigns | Annual brand budget; brand-level renewal date, where it applies |
| Campaign | Brand | tags many Stakeholders | Flight dates, channel, deliverables |
| Stakeholder | Brand and/or Campaign | tagged across many objects | Role type, date of last contact |
| Renewal | Client or Brand | attaches to one contract | Named owner, notice period, probability |

In practice, one client record unfolds like this:

- **Client:** Acme Group
    - **Brand:** Acme Snacks
        - **Campaign:** Spring retail launch
        - **Campaign:** In-store sampling programme
    - **Brand:** Acme Beverages
        - **Campaign:** Always-on social
    - **Renewal:** master contract, owner the Acme account director, due January 2027
    - **Renewal:** Acme Beverages statement of work, owner the Acme Beverages brand lead, due September 2026

Kaizan's 2026 Client Service Benchmark, built from an anonymised dataset of real account activity, found the strongest-performing accounts actively engage an average of 242 client stakeholders, against 142 on the weakest accounts, while holding the same ratio of roughly nine client contacts for every person on the agency team (Kaizan, [The Client Service Benchmark 2026](https://kaizan.ai/resources/white-paper/) (Vol. 01, May 2026), kaizan.ai/white-paper). Collapse 242 people into one flat Contacts list under a single Account record and nobody can tell which brand or campaign any of them belongs to. That's usually the point where stakeholder mapping in the CRM platform stops being trusted and starts living in someone's personal notes instead, which means lost client data and weaker client engagement.

## What client data to track against each object

Once the five objects exist, each one needs its own short field list. Keeping those fields accurate is its own routine, covered in [CRM hygiene for account teams](https://kaizan.ai/blog/client-software/crm-hygiene-for-account-teams/). This isn't exhaustive, and an agency should drop anything it won't actually keep current or keep accurate as client data for reporting and follow-up, but it's the starting set we'd build from.

| Object | Fields to track |
| --- | --- |
| Client | Name and legal entity; master contract type, end date and notice period; total annual value; senior agency sponsor; rolled-up health status |
| Brand | Name linked to its Client; services in scope; annual budget; brand-level renewal date; brand health status; agency-side and client-side leads |
| Campaign | Name linked to its Brand; flight dates; channel and deliverables; budget; status; outcome summary |
| Stakeholder | Name, title and email; role type; date of last contact; agency-side relationship owner; engagement notes |
| Renewal | Contract it attaches to; renewal date and notice period; named owner; stage or probability; key risks |

The detail behind each row follows.

**Client fields**

- Client name, legal entity, and relevant contact details
- Industry and vertical
- Master contract type: MSA, retainer, or project-only
- Master contract end date and required notice period
- Total annual value across all brands
- Senior agency sponsor, the executive who owns the relationship
- Rolled-up health status, built from the brands underneath it

**Brand fields**

- Brand name, linked to its parent Client
- Services in scope for this brand
- Annual brand budget
- Brand-level renewal date, where the brand runs its own statement of work
- Brand health status
- Agency-side brand lead

- Client-side marketing lead, where record ownership or support sits with the client's marketing team
- Client-side marketing lead

**Campaign fields**

- Campaign name, linked to its parent Brand
- Flight dates: start and end
- Channel and deliverables
- Budget
- Status for marketing campaigns: briefed, in production, live, wrapped, reported
- Outcome summary once it closes

**Stakeholder fields**

- Name, title, email, linked to one or more Brands or Campaigns
- Role type: decision-maker, day-to-day, procurement, legal, finance, executive sponsor
- Date of last contact
- Agency-side relationship owner
- Engagement notes: sentiment, preferences, what they've asked for, and relevant CRM-held relationship context

**Renewal fields**

- Contract it attaches to: Client-level or Brand-level
- Renewal date and required notice period
- Named owner, never "the account team"
- Stage or probability within the sales pipeline
- Key risks logged against it, including blockers in the sales process

## The fields that matter most around a renewal in the client journey

Of every field across the five objects above, three are the most useful to watch ahead of a renewal.

The first is a named renewal owner. The most common gap we see in agency CRMs isn't a missing renewal date, it's a renewal with no single person accountable for it, a gap that usually only surfaces once the renewal is already at risk. Good pipeline management around renewal follow-up matters just as much as having the date in the first place.

The second is decision-maker contact recency, not decision-maker count. Kaizan's [2026 Client Service Benchmark](https://kaizan.ai/resources/white-paper/) found that top- and bottom-performing accounts engage almost the same share of their defined decision-makers, roughly half either way (52.7% vs 50.0%). The gap isn't who gets contacted. It's how often: top accounts run 1.8 times more decision-maker calls and twice as many decision-maker emails as the weakest accounts. Source: Kaizan, The Client Service Benchmark 2026 (Vol. 01, May 2026), kaizan.ai/white-paper. The difference sits in how often the direct contact happens, not in how many people are mapped. A CRM field for "decision-maker last contacted" is more useful to watch than a field for "number of decision-makers mapped."

The third is tracking the renewal at the right object. A master contract renewal and a single brand's statement-of-work renewal are different events, with different notice periods and different people in the room. Attach both to the Client record and the brand-level one gets missed, because renewals move through a different client journey across brand and client touchpoints than the one everyone's watching.

Kaizan's analysis of client accounts adds context, with associations rather than causes. In the 8 weeks before a cut, 42% of what clients said was risk, against 29% before growth. In the month before a renewal or upsell, accounts had more meetings already in the diary than usual, and Kaizan's read of positive client sentiment rose in the weeks before a renewal or upsell. Source: Kaizan analysis of 302 client accounts across 22 organisations, February to November 2026.

> For me, it's a relationship builder. I've been doing this for 30 years. I'm a pick-up-the-phone, I'm-going-to-come-and-see-you kind of person, and we don't live in that world any more.
>
> — MD and Chief Client Officer, Agency Client B (full-service advertising agency)

The fields in a CRM don't build that relationship. They just need to be structured so the team can see where it's thinning before a renewal date forces the conversation.

## How to build this CRM solution in Salesforce or HubSpot

Most agencies already have CRM software in place, usually Salesforce or HubSpot CRM, and if you are still comparing options, our guide to [client management software for agencies](https://kaizan.ai/blog/client-software/client-management-software-for-agencies/) sorts the tools by type. The fix here isn't new software. It's a different object structure inside the CRM already paid for.

**In Salesforce.** Salesforce is a CRM platform with configurable crm features that suit this model well. Custom objects are available on Enterprise (up to 200) and Unlimited (up to 2,000) editions, so the five-object model in this guide fits comfortably. Build Brand as a custom object with a lookup to Account (Client). Build Campaign as a custom object related to Brand, or repurpose Salesforce's native Campaign object if the team already uses it for attribution and marketing automation workflows. Model Stakeholder as Contact records joined to Brand and Campaign through a junction object carrying a Role picklist, so one person can sit on several brands without duplicating their record. Track Renewal as an Opportunity record type attached to Brand or Account, with a required Owner field and its own Close Date, kept separate from any other renewal on the account.

**In HubSpot.** For agencies using a marketing crm or marketing crm solution, the native Company, Contact and Deal objects won't stretch this far on their own. HubSpot's custom objects sit behind the Enterprise tier and are capped at 10 by default (more can be purchased), per [HubSpot's custom objects documentation](https://developers.hubspot.com/custom-objects-schema-pilot) and its [knowledge-base page on creating custom objects](https://knowledge.hubspot.com/object-settings/create-custom-objects), so plan the object count carefully before committing to this model. Within that limit, build Brand as a custom object associated to Company. Campaign can reuse HubSpot's native Campaigns tool if brand-level reporting isn't required, or a custom object if it is. Model Stakeholder as Contacts with a custom Role property, associated to Brand through HubSpot's native object associations. Track Renewal as a Deal associated to Brand (or Company), with a mandatory Deal Owner property and a Renewal Date property kept separate from Close Date.

Even an easy to use crm still needs the right custom structure for agency workflows.

Whichever platform the agency runs, one decision matters more than any field name: which object level owns the renewal, client or brand. A master contract renewal and a single brand's statement-of-work renewal are different events with different notice periods, and this is usually where a renewal gets missed. Confirm the exact object and property limits against the agency's own Salesforce or HubSpot edition before committing to a rollout timeline, since both platforms revise these limits from time to time. Kaizan connects natively to both platforms, reading the CRM records this guide describes and turning them into client insights rather than asking a team to maintain a second copy of them ([see integrations](https://www.kaizan.ai/integrations/)).

## What still won't fit in a CRM, and where it belongs

A CRM is a system of record: client relationship management software, or a crm solution, that stores what a person decided to type in. It was never built to capture what happened: the call where a brand manager mentioned a reorganisation, the email thread where procurement asked about pricing before anyone flagged it internally, or a stakeholder going quiet for six weeks before a QBR.

Those signals are the leading indicators for whether the five objects above are about to change, and while a CRM may offer client analytics, a renewal probability field only moves because a person updated it, usually after the fact.

This is the layer a CRM alone doesn't reach, and it's also where the data behind this guide's field lists should come from if an agency wants it populated automatically rather than typed in by an account director on a Friday afternoon. Tools built specifically to capture client conversations and turn them into a relationship health signal, such as Kaizan's [CARE](https://www.kaizan.ai/product/#health-model), sit on top of the CRM rather than replacing it, while automation tools can support cleaner data capture and follow-up: the client, brand, campaign, stakeholder and renewal structure stays the system of record, while the signal layer surfaces which stakeholder has gone quiet, which brand's renewal risk is climbing, and who on the account team needs to make a call this week.

An agency doesn't need to rip out Salesforce or HubSpot to get this. It needs the CRM holding the right five objects, and something reading the conversations that happen around them to support business growth.

## Frequently asked questions

**What should an advertising agency track in its CRM beyond deals?**
An advertising agency should track client data at five levels beyond deals: client, brand, campaign, stakeholder and renewal. Each level has its own owner and fields, so a client with several brands can be reported on by brand, with each renewal tracked against the contract it actually belongs to.

That structure also supports client segmentation when one agency serves multiple brands under the same client, making personalised marketing more relevant and helping teams send personalised messages based on the right account context.

Purchase history only matters where the relationship includes commercial or campaign-spend context; otherwise, keep the focus on account structure, contacts, delivery signals, and renewals.

**Can Salesforce or HubSpot handle a client-brand-marketing campaigns hierarchy out of the box?**
Yes, with configuration. Salesforce can model parent-child relationships, multiple brands and shared stakeholders through custom objects, while HubSpot's default company, contact and deal model is usually too flat for agencies and needs custom objects or associations. In both, the harder question is whether the team will keep the structure consistent and owned.

Salesforce is highly flexible and can model complex parent-child relationships, multiple brands, regional entities, and shared stakeholders. That makes it a strong fit if your agency structure is layered or unusual.

HubSpot can also work, but its default company-contact-deal model is often too flat for agency environments with holding groups, multiple brands, and overlapping decision-makers. Even in HubSpot CRM, out-of-the-box objects are often insufficient, so agencies usually need custom associations or custom objects.

The right platform should also support the sales process and give clear sales pipeline visibility without forcing unrelated brands into a single record. The best choice depends on your business objectives and the marketing features you actually need.

In both systems, the issue usually is not whether the platform can technically store the structure. It is whether your team can use that structure consistently without creating messy data, duplicate accounts, or unclear ownership.

**Can a CRM predict which advertising clients will leave?**
A CRM can flag renewal risk, but only as far as it captures what is happening in the relationship. Static fields alone cannot predict who will leave, because they move only when someone updates them. Pairing structured records with signals from ongoing client communications lets teams act on account risk earlier. A better CRM strategy combines the two, which also helps marketing efforts indirectly.

**Should a renewal be tracked at the client level or the brand level?**
Track the renewal at the level of the contract being renewed. If the master agreement is with the client, keep the renewal at client level; if the active contract sits with the brand, place it there. That choice decides who owns the follow-up, which notice period applies and when the renewal gets seen. This choice affects pipeline management, ownership, and follow-up for current and potential clients only when the agency is upselling or expanding the account.
