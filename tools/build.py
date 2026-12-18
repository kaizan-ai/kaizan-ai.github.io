#!/usr/bin/env python3
"""
Kaizan website build script.

Generates static HTML pages from shared templates + data dicts.
Run: `python tools/build.py` from the repo root.
Output: writes index.html, product/index.html, etc. into the current dir.

When you add a blog post, append to POSTS at the bottom of this file
and re-run the script. /blog/index.html (hidden) will pick it up.
"""

from __future__ import annotations
import json
import os
import re
import sys
from html import escape
from pathlib import Path
from textwrap import dedent
from urllib.parse import quote

import blog  # tools/blog.py - Markdown blog pipeline (loads content/blog/*/index.md)


# ─────────────────────────────────────────────────────────────────────
# DATA
# ─────────────────────────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parents[1]

# Top-nav. The "Blog" item points to /insights/ (matches the design canvas
# behaviour where the "Blog" nav target was the Insights page). The hidden
# /blog/ landing is NOT in the nav by design.
NAV = [
    # nav_html renders "Product" as a hover dropdown listing PRODUCT_MENU
    # (Integrations lives under it, so it has no top-level nav item).
    ('Product',      'product/'),
    # Sentinel: nav_html renders this as a hover dropdown listing PERSONA_LIST.
    ('Product Guides', '__personas_dropdown__'),
    ('Get a Quote',  'pricing/'),
    # TODO: re-enable "Clients" nav item once the customer-stories content is ready.
    # ('Case studies', 'case-studies/'),
    # Sentinel-ish: nav_html renders "Resources" as a hover dropdown listing
    # RESOURCES_MENU. The trigger itself points at the Knowledge Hub.
    ('Resources',    'resources/'),
    ('About',        'about/'),
    # Plain text nav link (relative, so it resolves to /referral-partners/ on UK
    # and /us/referral-partners/ on US via normal relative paths).
    ('Partner Programme', 'referral-partners/'),
]

# ─────────────────────────────────────────────────────────────────────
# DEMO BOOKING - anti-bot interstitial.
# "Book a demo" buttons across the site point at /demo/ (see render_demo)
# rather than the raw booking link, so crawlers can't harvest the booking
# URL and hammer the calendar. /demo/ shows a Cloudflare Turnstile
# human-check; only after it passes does the page reveal the (base64-obfuscated)
# calendar URL and redirect. CALENDAR_URL never appears as a plain href in the
# generated HTML.
#
# UK and /us/ each book via their own Calendly link (rep-specific - UK is
# Glen, US is Ray); /us/'s is US_CALENDAR_URL, substituted in by
# build_us_locale().
#
# TURNSTILE_SITE_KEY: public, safe to commit. Create a Turnstile widget in the
# Cloudflare dashboard (scoped to kaizan.ai) and paste its Site Key here. Until
# a real key is set, /demo/ will not render the widget.
CALENDAR_URL = 'https://calendly.com/glen-kaizan/30min'
TURNSTILE_SITE_KEY = '0x4AAAAAADx9Zptj_zGxAWBm'

# Sub-links shown in the "Product" nav dropdown. The "Product" trigger itself
# opens the dropdown (no direct link); "Overview" is the /product/ page.
PRODUCT_MENU = [
    ('Overview',     'product/'),
    ('Integrations', 'integrations/'),
]

# Sub-links shown in the "Resources" nav dropdown. The "Resources" trigger
# itself points at the Knowledge Hub (knowledge-hub/, set in NAV above); the
# dropdown lists the other resources. FAQ maps to /faq/; Security is the
# Trust & Security page. Third column class (is-yellow / is-mute) is reserved
# for an optional glyph treatment.
RESOURCES_MENU = [
    ('All resources', 'resources/',      'is-mute'),
    ('Blog',          'blog/',           'is-mute'),
    ('Client Service Benchmark 2026',   'resources/white-paper/', 'is-mute'),
    ('Client Health Playbook', 'resources/client-health-playbook/', 'is-mute'),
    ('Case studies',  'case-studies/',   'is-mute'),
    ('Knowledge Hub', 'knowledge-hub/',  'is-mute'),
    ('Hall of Fame',  'hall-of-fame/',   'is-mute'),
    ('FAQs',          'faq/',            'is-mute'),
    ('Security',      'security/',       'is-mute'),
]

# Client-logo marquee. Each entry is a dict with name + filename in
# assets/img/clients/. Add or remove entries here to update the homepage
# marquee - the build picks them up automatically.
CLIENT_LOGOS = [
    # A few clients lead in, then the US clients (US market push) land around the
    # middle - so US prospects catch familiar logos once they've scrolled to the
    # band, rather than the US set scrolling past before they get there.
    dict(name='The Kite Factory',         file='the-kite-factory.png'),
    dict(name='Scale Digital',            file='scale-digital.png'),
    dict(name='Tradedoubler',             file='tradedoubler.png', h=38),
    dict(name='Open Partners',            file='open-partners.svg'),
    dict(name='Verkeer',                  file='verkeer.png'),
    # US clients - order as supplied.
    dict(name='Gravity Global',           file='gravity-global.svg'),
    dict(name='Transmission',             file='transmission.png'),
    dict(name='Acceleration Partners',    file='acceleration-partners.png', h=58),
    dict(name='Marketing Architects',     file='marketing-architects.png'),
    dict(name='SearchLab',                file='searchlab.png'),
    dict(name='NP Digital',               file='np-digital.png', big=True),
    dict(name='Other.',                   file='other.png', big=True),
    dict(name='The Gap Partnership',      file='the-gap-partnership.svg', big=True),
    # Remaining clients.
    dict(name='AMS',                      file='ams.png', treat='detail', h=74),
    dict(name='Assembly Global',          file='assembly-global.svg', h=40),
    dict(name='Click Through Marketing',  file='click-through-marketing.png'),
    dict(name='Collective Content',       file='collective-content.svg'),
    dict(name='Gifta',                    file='gifta.png', treat='soft', big=True),
    dict(name='Kohort',                   file='kohort.png'),
    dict(name='Medialab',                 file='medialab.png'),
    dict(name='PASHN Media Agency',       file='pashn-media-agency.svg', treat='light', h=40),
    dict(name='Viola',                    file='viola.png'),
    dict(name='Webtopia',                 file='webtopia.png', h=58),
]
INTEGRATIONS = ['Salesforce', 'Gmail', 'Slack', 'Google Calendar',
                'Teams', 'Zoom', 'Outlook', 'Notion', 'Asana']

# Acme Creative - the dummy customer used in product mocks
ACME = dict(name='Acme Creative', arr='£1.2M ARR', health=87, delta='+12',
            csat=8.4, escalations='−30%')

# Customer pull-quotes (verbatim from the brief)
QUOTES = [
    dict(q='Kaizan provides a view of the real-time sentiment and service levels across our clients.',
         name='Mark Raymond', role='Co-founder', co='Anything Is Possible', tone='warm'),
    dict(q='Our clients expect us to innovate, and they’ve been excited about our use of Kaizan.',
         name='Gabriella Krite', role='Managing Partner, Operations', co='The Kite Factory', tone='sand'),
    dict(q='We’ve seen the sentiment of every client go up.',
         name='Hannah Carthy', role='MD', co='Verkeer', tone='olive'),
    dict(q='Kaizan is now fundamental to the team and managing client relationships.',
         name='Stephen Kerin', role='Director', co='Scale Digital', tone='gold'),
    dict(q='30% fewer client escalations since we rolled out Kaizan across the team.',
         name='Gravity Team', role='Client Services', co='Gravity Advertising', tone='clay'),
]

# Personas - one template, eight personas.
# Section structure per page: Hero -> Why X love Kaizan -> Product surface ->
# FAQs -> Other personas -> Closing CTA.
#
# h1 is split into (head, highlighted, tail). Either head or tail can be ''.
# love is a list of (title, description) tuples; if 4 items, rendered as a
# 2x2 grid; if 3 items, rendered as a 3-col grid.
# quote_* fields drive the hero quote card (circular photo + pull quote +
# attribution + "Read more" pill linking to quote_cta_href).
PERSONAS = {
    'account-manager': dict(
        eyebrow='FOR · CLIENT SERVICE / ACCOUNT MANAGER',
        role='account managers',
        role_cap='Account Managers',
        h1=('Get your', 'day back.', ''),
        sub=("Kaizan removes the admin and surfaces the next best action on every client - "
             "so you spend your time on the work only you can do."),
        meta_title='AI Client Intelligence for Account Managers',
        meta_description='Get your day back. Kaizan removes the admin and surfaces the next best action on every client, so you can focus on the work only you can do.',
        quote_bg='radial-gradient(circle at 35% 30%, #D8A056, #6E3E10)',
        quote_pull=('The Client 360 gives us an at-a-glance view of what’s going on in our clients’ '
                    'worlds. We can then come up with ideas off the back of that. Previously, we were '
                    'having to do lots of desk research, and that took an awfully long time.'),
        quote_name='Fiona Skilton',
        quote_role='Client Services Director',
        quote_co='Collective Content',
        quote_nudge=False,
        quote_cta='Read the Collective Content case study →',
        quote_cta_href='blog/client-health/from-reactive-to-proactive-client-teams/',
        love=[
            ('Admin disappears.',
             "Notes, action capture, follow-up chasing, status updates - Kaizan handles the work "
             "that fills your day but never moves a client forward. Your time goes back to thinking "
             "and client conversations."),
            ('Next best action, surfaced.',
             "After every meeting and across every client, Kaizan tells you the move that matters "
             "most - the email to send, the stakeholder to nurture, the risk to address - so you're "
             "never wondering what to do next."),
            ('Stay on top of every commitment.',
             "Every promise, every action, every deadline - tracked across every client and "
             "surfaced before it slips."),
            ('An AI Helper working alongside you.',
             "Drafting follow-ups before you've left the meeting, prepping your next conversation "
             "while you're in another, watching for client signals overnight - your always-on "
             "associate."),
        ],
        product_h2='The product surface an account manager actually touches.',
        products=[
            ('Meetings & commitments',
             'Every call auto-captured. Notes, actions, decisions, owners and deadlines tracked '
             'across every client - so the admin disappears and nothing slips.'),
            ('Next-best-action briefing',
             'Your portfolio ranked overnight. Each morning, the three moves that matter most - '
             'the email to send, the stakeholder to nurture, the risk to address.'),
            ('AI Helper',
             'Your always-on associate. Drafts follow-ups before you’ve left the meeting, preps '
             'the next conversation while you’re in another, watches for client signals overnight.'),
        ],
        schema=True,
        ld_undated=True,
        faqs=[
            ('Does it work with Zoom, Teams, and Google Meet?',
             "Kaizan joins meetings across Zoom, Teams and Google Meet automatically - "
             "calendar-based, so you don't add it manually each time. Notes, actions and decisions "
             "land in the same place no matter where the conversation happened."),
            ("Will my client know it's listening - what do I tell them?",
             "You stay in control of disclosure. Kaizan supports the consent flows your clients "
             "expect, and we share language teams use in the first conversation so it lands "
             "professionally rather than as a surprise."),
            ('I run 15 clients. Can I see what needs my attention without checking each one?',
             "That's the default view. Kaizan ranks the whole portfolio by what's changed "
             "overnight and surfaces the next best action per client, so you start the day with "
             "the handful of things that actually matter - not fifteen tabs."),
            ('Does it sync with HubSpot / Salesforce so I’m not double-entering?',
             "Kaizan connects to HubSpot and Salesforce and reads your existing records, so contacts, "
             "activity and notes stay current without manual data entry. If "
             "your CRM isn't on the list, the API covers anything not natively integrated."),
        ],
        cta='See Kaizan for account managers.',
    ),

    'client-service-director': dict(
        eyebrow='FOR · CLIENT SERVICE DIRECTOR',
        meta_title='AI Portfolio Risk Alerts for Service Directors',
        meta_description='Spot client dissatisfaction before the renewal call, onboard new team members in days and see portfolio patterns no single account manager can.',
        schema=True,
        role='client service directors',
        role_cap='Client Service Directors',
        h1=('Run your portfolio with', 'eyes open', '.'),
        sub=("Onboard new team members in days. Catch dissatisfaction before the renewal call. "
             "See the patterns across your portfolio that no individual AM can spot alone."),
        quote_bg='radial-gradient(circle at 30% 30%, #B58A4F, #4A2A0E)',
        quote_pull=('We have a target of achieving 20% better efficiency across the business. 20% '
                    'less time spent on administration. Kaizan has significantly helped us achieve '
                    'that target.'),
        quote_name='Derek Grant',
        quote_role='VP Operations & General Manager UK / US',
        quote_co='Tradedoubler',
        quote_nudge=False,
        quote_cta='Read the Tradedoubler case study →',
        quote_cta_href='blog/agency-profitability/tradedoubler-20-percent-efficiency-gain/',
        love=[
            ('Onboard new team members in days, not months.',
             "Every client's history - meetings, decisions, stakeholders, context, and key client "
             "relationship details - searchable from day one. New joiners are useful immediately "
             "instead of spending a quarter getting up to speed, which helps client teams create "
             "more value across the business."),
            ('Proactive risk alerts.',
             "Kaizan flags client dissatisfaction, slipping sentiment, and emerging issues across "
             "the portfolio - so you intervene before the conversation where they tell you it's "
             "over. That makes it easier to protect retention, keep stakeholders engaged, and "
             "track client satisfaction before small issues turn into bigger ones."),
            ('Patterns across the portfolio.',
             "Pricing pushback on three clients, scope creep on four, the same stakeholder "
             "concern in two - themes your team can't see one account at a time, along with "
             "growth opportunities across every client. One late reply or ignored message can "
             "also reveal where relationships may need attention."),
            ('AI Helpers watching the portfolio while you sleep.',
             "Risk signals collected overnight, the morning briefing ready before standup, the "
             "team primed on what needs attention - without you having to assemble the meeting "
             "yourself."),
        ],
        love_h2='The things Client Service Directors love for client satisfaction.',
        product_h2=('The whole portfolio on one page - ready for the conversation with your client teams, '
                    'not over their shoulder.'),
        faq_h2='The client relationship questions client service directors ask us.',
        products=[
            ('Portfolio dashboard',
             "Every account in the team’s book, scored across CARE so teams can measure "
             "relationship health and make smarter decisions with a single source of truth. "
             "Click any row for the conversations, contacts and signals underneath, including "
             "emails, calls and inbox activity tied to delivery, services and revenue."),
            ('Risk and coverage',
             "Accounts where coverage has thinned, sentiment has shifted or expansion threads "
             "have gone cold - flagged before the QBR."),
            ('Shared client view',
             "You and your AMs see the same picture of every relationship - same scores, same signals, "
             "same evidence. Standups stop being status theatre and start being decisions."),
        ],
        faqs=[
            ('How quickly can a new starter get up to speed on a client they’ve never worked on?',
             "From day one. Every meeting, decision, stakeholder and commitment on the account is "
             "searchable, with summaries on demand. Most directors tell us a new joiner "
             "contributes meaningfully inside their first week instead of the usual quarter."),
            ('How does Kaizan know when a client is unhappy - what signals does it use?',
             "Kaizan reads across the full conversational record - meetings, email and chat - for "
             "sentiment shifts, escalation language, stakeholder withdrawal and slipping commitment "
             "cadence. Risk signals surface on each client with the underlying evidence, giving "
             "teams answers through analysis so you act on context rather than a score in isolation."),
            ('Can we tune what counts as a risk for our business?',
             "Risk thresholds, signals and weightings are configurable to your portfolio. We "
             "calibrate during rollout so alerts match how your team actually thinks about account "
             "health - not a generic model."),
            ('How does it handle sensitive conversations - an AM venting, an internal disagreement?',
             "Internal conversations stay internal. Permissions, redaction rules and workspace "
             "boundaries are configurable so sensitive content doesn't surface outside the people "
             "it's meant for, and there are explicit controls for excluding 1:1s and team-only "
             "meetings."),
        ],
        cta='See Kaizan for client service directors.',
    ),

    'leadership': dict(
        eyebrow='FOR · SENIOR LEADERSHIP / DIRECTOR',
        meta_title='AI Client Intelligence for Senior Leaders',
        meta_description='See where each client can grow and catch risks early. Kaizan turns every meeting and signal into intelligence leaders use to plan growth and renewals.',
        schema=True,
        role='senior leaders',
        role_cap='Senior Leaders',
        h1=('See the path to', 'doubling revenue', ' on every client'),
        sub=("Kaizan turns every meeting, signal, and stakeholder into the intelligence you need "
             "to grow each client deliberately - and catch the risks that could cost you the "
             "relationship."),
        quote_bg='radial-gradient(circle at 30% 30%, #C99A66, #5A2E14)',
        quote_pull=('We’ve had numerous occasions where we’ve been able to spot and identify '
                    'high-risk clients that potentially were going to leave.'),
        quote_name='Brandon Smith',
        quote_role='Managing Director',
        quote_co='NP Digital',
        quote_nudge=False,
        quote_cta='Read the NP Digital case study →',
        quote_cta_href='blog/client-health/np-digital-ai-client-retention/',
        love=[
            ('The path to doubling revenue on every client.',
             "Kaizan surfaces where each relationship could grow - unmet needs, adjacent scope, "
             "stakeholders you don't yet know - so growth becomes a deliberate plan, not a hope."),
            ('Catch dissatisfaction before it costs you.',
             "Every client risk surfaced early, with signals on client satisfaction and sentiment "
             "plus the context to act on it - so renewal conversations are negotiations, not "
             "autopsies."),
            ('Decisions on data, not anecdotes.',
             "Which clients are profitable, where the hours go, what's actually working across "
             "the portfolio - finally legible."),
            ('AI Helpers running in the background.',
             "Weekly intelligence on every client delivered before Monday's exec meeting, with AI "
             "Helpers supporting client service teams by turning communications into useful "
             "information and handling follow ups or routine tasks in the background - the "
             "analysis layer working while you focus on the decisions."),
        ],
        love_h2='The things Senior Leaders love about AI helpers.',
        product_h2="The forward view of the business - built from client success teams' actual conversations.",
        faq_h2='The questions senior leaders ask us.',
        products=[
            ('Executive briefing',
             'Monday morning: one page on revenue at risk, expansion in flight, and which Heads '
             'need air cover this week. It also highlights recent account activity and '
             'recommended actions for the week.'),
            ('Renewal forecast',
             'Probability-weighted forecast for the next four quarters. Click any account to see '
             'the evidence underneath the score, including health, engagement growth, and '
             'relationship coverage.'),
            ('Board view',
             'Export-ready slides for the quarterly board pack: retention, coverage, '
             'time-to-resolve, expansion pipeline, service performance, and continuous '
             'improvement.'),
        ],
        faqs=[
            ('How does Kaizan identify growth opportunities on existing clients?',
             "Kaizan reads every conversation across the relationship and surfaces three things: "
             "unmet needs the client has voiced but you haven't quoted, adjacent scope the work "
             "is already touching, and stakeholders you don't yet know who influence the next "
             "decision. Each one comes with the evidence underneath."),
            ('How quickly do we see commercial impact?',
             "Portfolio-level signal usually lands inside the first month. Material impact on "
             "retained and expansion revenue typically shows up across two quarters, as the "
             "renewal and growth conversations Kaizan flagged early start closing differently."),
            ('Do we own our data, and can we get it all out if we leave?',
             "Your client data is yours. Full export is available at any time in standard formats, "
             "including the underlying information captured in Kaizan, and contract terms make "
             "that explicit rather than buried."),
            ('What does rollout look like - weeks, months, what’s the lift on our side?',
             "Weeks, not months. Your team's existing meetings, emails, chat and tools connect "
             "into Kaizan, which can add value quickly for agencies and consultancies; there's no "
             "data migration project, no per-seat rollout, no quarter of "
             "change management. Unlimited users, so you don't ration access while "
             "you scale."),
        ],
        cta='See Kaizan client success software for senior leadership.',
    ),

    'head-of-ai': dict(
        eyebrow='FOR · HEAD OF AI / CTO',
        role='AI and technology leaders',
        role_cap='AI and Technology Leaders',
        h1=('Your', 'client memory.', ' In the AI tools you already use.'),
        sub=("Turn every meeting, email, and decision into a unified client memory your AI tools "
             "can query - and a foundation for the custom products, services, and workflows your "
             "business wants to build."),
        meta_title='Client Memory for Heads of AI and CTOs',
        meta_description='Turn every meeting, email and decision into a unified client memory your AI tools can query, and a base for the products and workflows you want to build.',
        quote_bg='radial-gradient(circle at 30% 30%, #5F7E94, #1A2D3D)',
        quote_pull=('We have this huge dataset now… we can start making not just client decisions, '
                    'but product decisions.'),
        quote_name='Corin Ward',
        quote_role='Director of AI',
        quote_co='Tradedoubler',
        quote_nudge=False,
        quote_cta='Read the engineering architecture →',
        quote_cta_href='blog/ai-for-client-service/tradedoubler-quantifying-client-conversations/',
        love=[
            ('Your client memory, in the AI tools you already use.',
             "Kaizan is client success software that unifies every meeting, email, "
             "decision, and signal into queryable context via MCP from Claude, ChatGPT, or "
             "whatever model your org has standardised on, helping client service teams "
             "strengthen client relationships without replacing existing tools."),
            ('Build your own products, services, and workflows on top.',
             "The API gives client teams a full data layer to build custom client-facing products and "
             "internal workflows - without rebuilding the ingestion and unification work yourselves."),
            ('Enterprise-grade controls.',
             "SSO/SAML, custom retention, UK-only data residency - the controls procurement asks about, "
             "available from day one."),
        ],
        love_h2='The things AI, Technology Leaders, and client success teams love.',
        product_h2='The client intelligence software layer your team would have to build - already built.',
        faq_h2='The client conversations and questions AI and technology leaders ask us.',
        products=[
            ('Kaizan API',
             'RESTful and MCP endpoints for every primitive: clients, conversations, signals, '
             'drafts, scores. Drop into your existing internal tools to handle day-to-day '
             'tasks, improve productivity, and manage client relationships with more '
             'efficiency.'),
            ('MCP server',
             'Native MCP - any LLM your org has standardised on can query the unified client data '
             'layer for context and insights inside the tools client service teams already '
             'use, without bespoke glue.'),
            ('Governance console',
             'Eval runs, prompt versions, redaction rules, access logs. Everything your security '
             'review will ask for, in one place as you build products, services, and '
             'workflows for client-facing teams.'),
        ],
        schema=True,
        ld_undated=True,
        faqs=[
            ('Can I connect my own LLM via MCP, and what does the schema look like?',
             "Kaizan supports MCP natively - any LLM that speaks the protocol can query the "
             "unified client data layer, regardless of which model your org has standardised on. "
             "We share the schema and example queries in a technical session so your team can "
             "scope what they'd build first."),
            ('What can teams actually build on top of the API - any examples?',
             "API and MCP access is available on all plans. Customers use it for internal copilots "
             "that answer questions about a specific client, client-facing portals that pull live "
             "status, custom reporting into the BI tools they already run, and workflow "
             "automation across CRM, comms and project tools - anywhere the unified client data "
             "layer is useful."),
            ('Where is data stored, and what data residency options do you offer?',
             "Kaizan's data residency is UK only. Some third-party providers store their data "
             "in the U.S. or Europe."),
            ('What’s your SOC 2 / ISO 27001 / GDPR posture?',
             "Kaizan is built for enterprise procurement and the controls security and "
             "compliance teams expect - SSO/SAML, custom retention, and UK-only data residency. "
             "We share the full posture, certifications and reports under NDA so "
             "your security review has what it needs."),
        ],
        cta='See Kaizan for heads of AI and client service teams.',
    ),

    'project-manager': dict(
        eyebrow='FOR · PROJECT MANAGER',
        meta_title='AI Project Status and Scope Tracking for PMs',
        meta_description='One always-current view of every project, status and commitment. Kaizan drafts status updates, flags scope drift and feeds a live risk register for PMs.',
        schema=True,
        role='project managers',
        role_cap='Project Managers',
        h1=('Run the work.', "Don't chase it.", ''),
        sub=("Kaizan is client success software for project managers, client success teams, account "
             "managers, and leaders in client-service firms who need one always-current place to "
             "track every project, status, action, and decision, with AI Helpers watching "
             "progress 24/7. This page shows how Kaizan gives teams a unified project view, "
             "drafts status updates automatically, captures actions from meetings, connects with "
             "project tools, and flags risks early so less time goes into chasing updates and "
             "more goes into steering projects and strengthening client relationships."),
        quote_bg='radial-gradient(circle at 30% 30%, #6F8474, #1F3025)',
        quote_pull=('A lot of CS teams try to run without too many processes as they put the human '
                    'connection first. The processes are what help consistency across the client '
                    'set - a balance where people get to be people, but they’re protected by checks '
                    'that take out the guesswork.'),
        quote_name='Hannah Carthy',
        quote_role='Managing Partner',
        quote_co='Verkeer',
        quote_nudge=True,
        quote_cta='Read the Verkeer case study →',
        quote_cta_href='blog/qa/cs-leader-qa-hannah-carthy-verkeer/',
        love=[
            ('One unified place for every project.',
             "Meetings, actions, decisions, commitments, status, and other client interactions and "
             "communications - across every client and every team - in one always-current view. "
             "No more hunting through Slack, emails, and three project tools to find out what's "
             "actually going on."),
            ('Status reports write themselves.',
             "Every meeting's actions, decisions, and owners captured automatically - so Friday "
             "afternoons stop being eaten by retrospective documentation."),
            ('An AI Helper working on your projects 24/7.',
             "Watching for slippage, drafting status updates before the standup, and supporting "
             "follow ups while you're in another meeting - your always-on associate."),
        ],
        love_h2='The things Project Managers love about AI helpers.',
        product_h2="The PM's leverage with client success software: less chasing, more steering.",
        faq_h2='The questions project managers and client success teams ask us.',
        products=[
            ('Status drafter',
             'A draft client update built from the week’s actual conversations and account data, '
             'ready to edit - every Friday, or every Monday, with usable intelligence for '
             'project teams.'),
            ('Scope sentinel',
             'Flag the moment client language drifts beyond the SOW, helping teams catch risks '
             'to the business early. Optional auto-tag in the project tracker.'),
            ('Live risk register',
             'A risk register fed from account activity and sentiment across the team, so issues '
             'surface earlier. Kaizan also helps teams review relationship coverage and health '
             'as signals.'),
        ],
        faqs=[
            ('Does it sync into Asana / Monday / ClickUp / Jira?',
             "Kaizan integrates with Asana, Monday, ClickUp and Jira, so actions, owners and "
             "status flow both ways without manual re-entry, giving connected teams better "
             "visibility into growth opportunities. Anything not natively integrated is "
             "reachable via the API."),
            ('Can it tell the difference between an action item and general discussion?',
             "Kaizan separates actions, decisions and commitments from general discussion, "
             "attributes each one to the right owner, and links it back to the moment in the "
             "meeting it came from. You review and confirm - nothing routes downstream until you do."),
            ('What if a meeting happened offline - can I add decisions and actions manually?',
             "Manual entry sits alongside automatic capture from calls and emails. Add or edit actions, decisions and "
             "notes directly, and they're treated as first-class items - owned, tracked and "
             "followed up like anything Kaizan captured itself."),
            ('Can captured actions be assigned automatically based on who said what?',
             "Kaizan attributes actions to the person who took them on in the conversation, and "
             "routes them into your project tool of choice - with optional human review before "
             "anything is auto-assigned, supporting engagement growth and revenue while ensuring "
             "the system never overrides judgement."),
        ],
        cta='See Kaizan for project managers.',
    ),

    'new-business': dict(
        eyebrow='FOR · NEW BUSINESS / SALES',
        meta_title='Pitch Prep and Account Growth for New Business',
        meta_description='Prepare for pitches without hours of research. Kaizan surfaces stakeholder context, competitor signals and expansion opportunities for new business teams.',
        schema=True,
        role='new business leaders',
        role_cap='New Business Leaders',
        h1=('', 'Pitch warmer.', ' Grow existing clients deliberately.'),
        sub=("Kaizan is client success software for new business leaders, account managers, client "
             "service teams, and senior leaders who want to prepare better for pitches and grow "
             "existing clients without losing hours to research. It surfaces the intel, key "
             "moments, stakeholder context, market and competitor signals, and expansion "
             "opportunities that matter most, so teams can spend prep time on the conversation, "
             "not the digging, and show up better in every client meeting."),
        quote_bg='radial-gradient(circle at 35% 30%, #8AAEAE, #1F4040)',
        quote_pull=('The biggest impact of Kaizan is the time it gives us back and the productivity that comes with it. In meetings to be '
                    'more present and engaged - and afterwards, a resource we can drop back into '
                    'to make sure we’re doing the things we said we’d do.'),
        quote_name='Adam Hopkinson',
        quote_role='Agency Owner',
        quote_co='PASHN',
        quote_nudge=False,
        quote_cta='Read the PASHN case study →',
        quote_cta_href='blog/agency-profitability/pashn-protect-revenue-save-time/',
        love=[
            ('Walk into every pitch already prepared.',
             "Stakeholder intel, market context, competitor positioning, the prospect's recent "
             "moves - all surfaced before you walk in, so prep time goes on the pitch, not the "
             "research."),
            ('See where existing clients are ready for more.',
             "New initiatives, leadership changes, unmet needs, frustrations with current scope - "
             "Kaizan surfaces growth opportunities and signals expansion potential in existing "
             "accounts, so you stop relying on AMs to remember."),
            ('Know who actually decides.',
             "Stakeholder maps surface the real influencers - not just the people in the meeting "
             "- so teams can better understand who shapes decisions and spend their influence "
             "where it counts."),
            ('AI Helpers prospecting while you sleep.',
             "Watching target accounts for leadership changes, funding rounds, and buying signals "
             "- and monitoring your inbox for timely cues - so they help build a better start to "
             "the day, not a cold start."),
        ],
        love_h2='The things New Business Leaders love about client relationships.',
        product_h2='Pitch from a position of knowing with AI helpers - not guessing.',
        faq_h2='The questions new business leaders ask us.',
        products=[
            ('Prospect dossier',
             'Every chemistry meeting and call distilled into a one-page brief to help you '
             'measure what matters in prospect interactions and pull a reliable source of '
             'account intelligence: priorities, language, decision criteria, internal politics.'),
            ('Shortlist intel',
             'When prospects mention competitors, you see it - so your team can act directly, '
             'with better answers and the rebuttal slide ready before they ask the question.'),
            ('Pitch tailoring',
             "Pre-pitch checklist: have we addressed what they actually said matters, and what "
             "steps are needed to close gaps in this deck and improve the final result?"),
        ],
        faqs=[
            ('Can I use it on prospects, or only on existing clients?',
             "Both. Kaizan runs on prospects and on the existing portfolio, which is the point - "
             "your pitch motion and your growth motion run off the same intelligence layer for "
             "more value across the portfolio, not two disconnected stacks. Teams also assess "
             "account health on existing clients through continuous measurement."),
            ('Where does market and competitor intel come from, and how current is it?',
             "Intel is pulled from the client conversations Kaizan captures across your accounts "
             "and target list - including calls, email, and each message as part of wider "
             "communications - plus the external sources it monitors, giving teams a reliable "
             "source of truth that is refreshed automatically so what you walk into a pitch with "
             "is current, not a stale dossier. CARE scores 24 relationship signals continuously "
             "across interactions and replaces a quarterly CSAT snapshot with a live score. CARE "
             "measures Client Satisfaction, Activity, Relationship, and Expansion in one score."),
            ('Can I export a briefing pack for a pitch in one click?',
             "One click. Kaizan compiles a pitch-ready briefing on demand: stakeholders, decision "
             "criteria, recent activity, competitor positioning and the talking points worth "
             "opening with - helping the team act faster on what just changed, exported in the "
             "format your team uses for pre-reads. AI Helpers automate follow-ups, save teams "
             "hours each week, and identify risk from recent interaction patterns. For example, "
             "Kaizan can flag a change in sentiment and activity before it becomes a wider issue."),
            ('Does it work alongside our prospecting tools (LinkedIn Sales Nav, Apollo, etc.)?',
             "Kaizan sits alongside your prospecting stack, not on top of it. It reads from the "
             "same activity layer your team already works in and feeds the intelligence your "
             "sellers use to prepare, pitch, follow up, serve prospects more effectively, and "
             "reduce prep friction. Those proactive actions help drive a 26%+ average revenue "
             "increase per client and protect 45% of at-risk revenue before issues arise."),
        ],
        cta='See Kaizan for every client and new business.',
    ),

    'performance': dict(
        eyebrow='FOR · PERFORMANCE / OPERATIONS',
        meta_title='Client Interaction Data for Operations Leaders',
        meta_description='See where the hours go, which processes are landing and how client sentiment is trending, with data that flows into the BI tools your team already uses.',
        schema=True,
        role='performance and operations leaders',
        role_cap='Performance and Operations Leaders',
        h1=('Turn every client interaction into', 'operational data', ''),
        sub=("See where the hours go, which processes are landing, and how sentiment is trending "
             "- all flowing into the BI tools you already use."),
        quote_bg='radial-gradient(circle at 35% 30%, #708FAA, #1F3A50)',
        quote_pull=('The level of information and the frequency of information is on a scale that '
                    'we’ve never been able to achieve before.'),
        quote_name='Gabriella Krite',
        quote_role='Managing Partner of Operations',
        quote_co='The Kite Factory',
        quote_nudge=False,
        quote_cta='Read The Kite Factory case study →',
        quote_cta_href='blog/client-software/kite-factory-unify-client-data/',
        love=[
            ('See where the hours actually go.',
             "Time across calls, comms, and meetings - per client, per team, per discipline - so "
             "profitability conversations happen on data, not feel."),
            ('Process compliance, finally visible.',
             "Are weekly status meetings happening? QBRs on cadence? Senior reviews on the right "
             "clients? Stop asking, start seeing - and use that visibility for continuous "
             "improvement."),
            ('Client sentiment trended over time.',
             "Not a snapshot - a trajectory you can correlate with the levers your team is "
             "pulling to improve client satisfaction and strengthen relationships."),
            ('AI agents running the reports overnight.',
             "Anomalies, outliers, and exceptions surfaced before the day starts - so these "
             "agents surface insights, help teams respond faster, and you act on what happened "
             "yesterday, not what surfaces a week later."),
        ],
        love_h2='The things Performance and Operations Leaders and client service teams love.',
        product_h2='Operational reporting that finally maps to what the client is actually thinking and improves client satisfaction.',
        faq_h2='The questions performance and operations leaders ask us.',
        products=[
            ('Expectation map',
             'For every client, what they say they care about, ranked by how often they raise it '
             'in conversation. Updated weekly to support continuous improvement.'),
            ('Drift alerts',
             "When the client’s language about success changes - different metrics, different "
             "timeframes, different competitors - the alert helps client service teams identify "
             "risks."),
            ('Auto-drafted weekly',
             'The Friday client update, drafted in your voice by AI agents around the metrics '
             'this client actually grades you on, so they can also respond to routine follow-up '
             'needs.'),
        ],
        faqs=[
            ('Can I export raw data into our warehouse / BI tool?',
             "Raw data exports into the warehouse and BI tools your team already runs, so client "
             "interaction data sits next to your other operational metrics rather than in a "
             "separate silo. API and MCP access is available on all plans if your stack "
             "needs something native."),
            ('What does Kaizan track out of the box vs. what we’d need to configure?',
             "Out of the box: time across calls, comms, meetings and notes; sentiment and stakeholder "
             "coverage; process adherence (QBR cadence, senior reviews, status meetings); "
             "commitments and slippage. Custom metrics, thresholds and definitions are configured "
             "to your operating model during rollout."),
            ('Can we build custom reports, or are we tied to your dashboards?',
             "Both. Kaizan ships dashboards out of the box and exposes the underlying data "
             "through the API, so your team builds whatever custom reporting your operation "
             "actually runs on, with actionable insights."),
            ('How does sentiment tracking work, and how reliable is it?',
             "Sentiment is derived from the language and behaviour across client conversations "
             "and calibrated to your portfolio during rollout. It's a trajectory signal - most "
             "useful as a trend correlated against the levers your team is pulling and client "
             "satisfaction, not a single number lifted out of context."),
        ],
        cta='See Kaizan for performance and operations.',
    ),

    'strategy-creative-marketing': dict(
        eyebrow='FOR · STRATEGY, CREATIVE, MARKETING',
        role='strategy, creative and marketing leaders',
        role_cap='Strategy, Creative and Marketing Leaders',
        h1=('Spend your hours', 'on the work.', ' Not catching up to it.'),
        sub=("Every conversation, decision, and signal on every client - ready the moment the "
             "brief lands."),
        meta_title='Client Context for Strategy, Creative and Marketing',
        meta_description='Every conversation, decision and signal on every client, ready when the brief lands, so strategy, creative and marketing teams can start from context.',
        quote_bg='radial-gradient(circle at 35% 30%, #B5A06D, #4A3D1A)',
        quote_pull=('Being across so many clients, I really struggled to make sure I had a good '
                    'understanding across all of our different client interactions and touch '
                    'points. Now I have much greater visibility into what’s going on day-to-day - '
                    'without the subjectivity of what my teams or even our clients are telling me.'),
        quote_name='Alex Beddoe',
        quote_role='Head of Biddable Media',
        quote_co='Transmission',
        quote_co_url='https://transmissionagency.com/',
        quote_nudge=True,
        quote_cta='Read the Transmission case study →',
        quote_cta_href='blog/ai-for-client-service/agency-leaders-act-on-ai-now/',
        love=[
            ('Walk into every brief with full context.',
             "Every meeting, every decision, every conversation - searchable and summarisable "
             "before the brief even lands on your desk."),
            ('Market and competitor intel as a creative input.',
             "Where the client is winning, where they're losing, what their audience is saying - "
             "feeding the work, not buried in an account team's CRM."),
            ('The "get me up to speed" hours, gone.',
             "New brief on a client you've not worked on? Joining a pitch team mid-flight? Ask "
             "Kaizan. Stop billing context-gathering as if it were the work."),
            ('AI Helpers monitoring market and competitors 24/7.',
             "Competitor moves, audience shifts, cultural signals - all current the moment a "
             "brief lands, so you skip the scramble to catch up."),
        ],
        product_h2='Strategy, creative and marketing - all running off the same live signal.',
        products=[
            ('Theme synthesis',
             "Cluster the language across 50+ meetings into the three themes that matter for "
             "next quarter’s strategy."),
            ('Brief enrichment',
             'Every brief auto-augmented with the last 30 days of client context: meetings, '
             'references, language patterns, hot buttons.'),
            ('Quote miner',
             'Every flattering thing a client said about working with you - surfaced, attributed, '
             'ready for sign-off and the next case study.'),
        ],
        schema=True,
        ld_undated=True,
        faqs=[
            ('Can I search across every meeting, brief, and document for a given client?',
             "Every meeting, brief, email and chat on a client is searchable in one place. You "
             "ask the question - Kaizan returns the answer with the source underneath, not just a "
             "list of links to wade through."),
            ('Will it summarise long client histories on demand?',
             "Long client histories summarise on demand, scoped to the question you're actually "
             "asking - the whole relationship, a single campaign, one stakeholder, a specific "
             "competitor mention. You stop billing context-gathering as if it were the work."),
            ('Can I pull insights straight into a creative brief or strategy doc?',
             "Insights, quotes and source-linked references pull directly into the tools your "
             "team writes briefs and strategy in, so the live signal lands inside the document "
             "rather than in a separate window your strategist has to flip to."),
            ('How fresh is the market and competitor intel?',
             "Market and competitor intel is monitored continuously and refreshed automatically. "
             "The moment a brief lands, you're working from current signal - not a deck someone "
             "updated three quarters ago."),
        ],
        cta='See Kaizan for strategy, creative and marketing.',
    ),
}

PERSONA_LIST = [
    ('account-manager',            'Client Service / Account Manager'),
    ('client-service-director',    'Head of Client Services'),
    ('leadership',                 'Senior Leadership'),
    ('head-of-ai',                 'Head of AI / CTO'),
    ('project-manager',            'Project Manager'),
    ('new-business',               'New Business / Sales'),
    ('performance',                'Performance / Operations'),
    ('strategy-creative-marketing','Strategy, Creative, Marketing'),
]

# Case studies - full detail pages
CASE_DATA = {
    'verkeer': dict(
        co='Verkeer', kind='Dutch agency · 40 people', tone='olive',
        headline='How Verkeer cut QBR prep from 6 hours to 40 minutes.',
        metric='2× QBR prep speed · 9.1 CSAT',
        quote='We cut account review prep from 6 hours to 40 minutes. The brief writes itself.',
        name='Hannah Carthy', role='MD',
        stats=[('83%','time saved on prep'), ('9.1','CSAT after 6 months'), ('28','accounts on Kaizan')],
        body=[
            ('Before Kaizan',
             "Quarterly business reviews were Hannah's least favourite part of the month. Each one "
             "meant pulling threads out of HubSpot, exporting Slack, scrubbing Gong calls, and "
             "writing a brief from scratch. The work was real but it was repeatable, which made "
             "it doubly painful."),
            ('What changed',
             "Kaizan's Insights agent now drafts the QBR brief automatically the week before each "
             "review. Health, sentiment, expansion signals and risk flags are all there in a "
             "single doc. Hannah edits, she doesn't write."),
            ('What it unlocked',
             "Verkeer's account managers spend the saved time on the conversations themselves. "
             "CSAT moved 1.4 points in two quarters. Three accounts that were quietly drifting got "
             "escalated and saved."),
        ],
    ),
    'the-kite-factory': dict(
        co='The Kite Factory', kind='Media agency · 120 people', tone='sand',
        headline='Three saves in one quarter that we would have missed.',
        metric='3 client saves · £480k retained',
        quote='Three client saves this quarter we would have missed without the Risk agent.',
        name='Gabriella Krite', role='Head of Operations',
        stats=[('3','at-risk saves in Q2'), ('£480k','revenue retained'), ('100%','AM adoption')],
        body=[
            ('The pattern',
             "Mid-tier accounts at TKF were churning quietly, sentiment dropped on calls a few "
             "weeks before any explicit signal. By the time the AM noticed, the client had already "
             "had the internal conversation."),
            ('What changed',
             "The Risk agent surfaces sentiment delta, response-time slippage and stakeholder "
             "change in a single weekly digest. Three accounts in Q2 were flagged early enough for "
             "the client partner to step in personally."),
            ('What it unlocked',
             "£480k of revenue retained that would otherwise have been a churn line item. More "
             "importantly, AMs trust the signal: adoption hit 100% within six weeks."),
        ],
    ),
    'jellyfish': dict(
        co='Jellyfish', kind='Global agency', tone='gold',
        headline='Standardised account health across 9 offices in a quarter.',
        metric='9 offices · 1 source of truth',
        quote='We standardised account health across 9 offices in a quarter.',
        name='Priya Shah', role='MD, EMEA',
        stats=[('9','offices live'), ('Q1 → Q2','rollout time'), ('1','source of truth')],
        body=[
            ('Before Kaizan',
             "Every Jellyfish region ran a slightly different account health framework. Comparing "
             "accounts globally was impossible; escalations got lost between time zones."),
            ('What changed',
             "Kaizan rolled out as the shared health layer. The Insights agent normalised signal "
             "across regions; the Risk agent gave global ops a single watchlist."),
            ('What it unlocked',
             "Priya's team can now answer “which accounts in EMEA need a partner conversation "
             "this week” in one minute, not one day."),
        ],
    ),
    'scale': dict(
        co='Scale Digital', kind='Consulting · 200 people', tone='warm',
        headline='Expansion signals that used to take weeks now hit the desk same day.',
        metric='2.1× upsell · same-day signal',
        quote='Expansion signals we used to miss now hit our desk the same day.',
        name='Stephen Kerin', role='Director',
        stats=[('2.1×','upsell vs prior year'), ('<24h','signal to action'), ('64','partners on platform')],
        body=[
            ('The problem',
             "Scale's partners knew expansion signals were buried in client conversations. The cost "
             "of mining them manually meant they almost never did."),
            ('What changed',
             "The Expansion agent watches every client thread for buying language, scope creep, "
             "and stakeholder shifts, flagging the partner the same day."),
            ('What it unlocked',
             "Upsell pipeline doubled year-on-year, and partners spend their selling time on real "
             "signals instead of cold check-ins."),
        ],
    ),
}

# Insights cards (the design's editorial blog) - content-light placeholders.
def cover(a, b, glyph):
    """Return a data:image SVG cover with a 2-stop gradient and a glyph."""
    svg = (
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 600 360'>"
        f"<defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'>"
        f"<stop offset='0' stop-color='{a}'/><stop offset='1' stop-color='{b}'/>"
        f"</linearGradient></defs>"
        f"<rect width='600' height='360' fill='url(%23g)'/>"
        f"<text x='50%' y='54%' text-anchor='middle' font-family='Georgia, serif' "
        f"font-size='120' fill='rgba(10,10,10,0.85)' font-weight='400'>{glyph}</text>"
        f"</svg>"
    )
    return "data:image/svg+xml;utf8," + quote(svg, safe="%/:=,;")

INSIGHTS_POSTS = [
    dict(cat='POV', t='What the top 10% of account managers do differently',
         d='Patterns we found across the highest-NPS teams, from briefing rituals to how they handle silence.',
         meta='9 min read', author='Glen Calvert', date='2 May 2026',
         img=cover('#FFB900', '#FFD86B', '01')),
    dict(cat='PRODUCT', t='Want to see Kaizan in action?',
         d='A 6-minute walk-through of the AI Assistant capturing a real client call and shipping the work behind it.',
         meta='6 min watch', author='Kaizan team', date='28 Apr 2026',
         img=cover('#0A0A0A', '#3A3A3A', '02')),
    dict(cat='BENCHMARK 2026', t='The 146% paradox',
         d='Why headline numbers hide risk, and the four leading indicators that actually predict the next year.',
         meta='18 min · gated', author='Pravin Paratey', date='21 Apr 2026',
         img=cover('#F1ECDD', '#E0D6BB', '03')),
    dict(cat='FIELD NOTES', t='The Monday briefing, decoded',
         d='What a good weekly client-health ritual looks like, from the firms running Kaizan in production.',
         meta='9 min read', author='Hannah Bowes', date='14 Apr 2026',
         img=cover('#D9E5DA', '#A8C4AE', '04')),
    dict(cat='INTERVIEW', t='A conversation with Waseem Ali',
         d='Why we call it Client Super Intelligence, and what changes when judgement becomes infrastructure.',
         meta='22 min listen', author='Glen Calvert', date='7 Apr 2026',
         img=cover('#FFB900', '#0A0A0A', '05')),
    dict(cat='BENCHMARK', t='The 2026 client-services benchmarks',
         d='Industry baselines for sentiment, coverage, account activity and engagement growth, with sources.',
         meta='12 min read', author='Kaizan Labs', date='30 Mar 2026',
         img=cover('#E8DFCB', '#FFB900', '06')),
]

# Blog posts now live as Markdown at content/blog/<slug>/index.md and are loaded
# by tools/blog.py (blog.load_posts()) in main() - no inline POSTS list.


# ─────────────────────────────────────────────────────────────────────
# RENDER HELPERS
# ─────────────────────────────────────────────────────────────────────

def E(s):
    """HTML-escape a string."""
    return escape(str(s), quote=True)


def relpath(depth: int) -> str:
    """Return ../../../ chain for a page nested N folders deep."""
    return '../' * depth


def asset_v(rel: str) -> str:
    """Cache-busting query string based on the asset's content hash.

    Returns "?v=<hash8>" if the file exists, or "" otherwise. Content-based
    (not mtime) so the value is identical across rebuilds and CI checkouts,
    and changes exactly when the asset itself changes - browsers and the CDN
    refetch only then.
    """
    import hashlib
    f = ROOT / rel
    try:
        return f'?v={hashlib.md5(f.read_bytes()).hexdigest()[:8]}'
    except OSError:
        return ''


def gtm_head_snippet() -> str:
    """Google Consent Mode v2 default state, and the GTM loader itself.

    Per Google's Consent Mode setup guide, the default 'denied' command must
    run before any Google tag's script executes (GTM included), and it should
    always be present (not conditionally injected) so it can receive consent
    updates. What actually fires past that point is decided per-tag:
      - Google's own tags (GA4/Ads tags configured inside the GTM container)
        read these signals automatically.
      - Third-party tags in this container (HubSpot, LinkedIn, ads pixels)
        only respect it if "Additional Consent Checks" is turned on for each
        tag inside the GTM container itself - that's GTM-admin configuration,
        not something this repo controls. See content/RUNBOOK or ask Claude
        for the setup checklist.
    consent.js calls gtag('consent', 'update', …) once a visitor chooses, and
    on every subsequent page view for a returning visitor.
    """
    return dedent('''\
        <!-- Google Consent Mode v2: deny non-essential storage until
             consent.js reads the visitor's saved choice (or they make one). -->
        <script>
        window.dataLayer = window.dataLayer || [];
        function gtag(){dataLayer.push(arguments);}
        gtag('consent', 'default', {
          'analytics_storage': 'denied',
          'ad_storage': 'denied',
          'ad_user_data': 'denied',
          'ad_personalization': 'denied',
          'functionality_storage': 'denied',
          'personalization_storage': 'denied',
          'security_storage': 'granted'
        });
        </script>
        <!-- Google Tag Manager -->
        <script>(function(w,d,s,l,i){w[l]=w[l]||[];w[l].push({'gtm.start':
        new Date().getTime(),event:'gtm.js'});
        function go(){var f=d.getElementsByTagName(s)[0],
        j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src=
        'https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);}
        /* Load after the page has loaded and the browser is idle (not in the critical path). */
        function later(){(w.requestIdleCallback?w.requestIdleCallback(go,{timeout:3000}):setTimeout(go,1500));}
        d.readyState==='complete'?later():w.addEventListener('load',later);
        })(window,document,'script','dataLayer','GTM-NCXT2FLQ');</script>
        <!-- End Google Tag Manager -->
        ''')


# ── Structured data (JSON-LD) ──────────────────────────────────────────
# Page-level URLs/language use tokens so the UK page and its /us/ mirror each
# resolve to their own URL (see _resolve_ld_tokens / build_us_locale).
LD_PAGE = '@@PAGE@@'
LD_LANG = '@@LANG@@'
LD_MODIFIED = '2026-10-09'
LD_ORG_ID = 'https://kaizan.ai/#organization'
LD_LOGO = 'https://kaizan.ai/assets/img/kaizan-schema-logo.png'
LD_SAMEAS = [
    'https://x.com/Kaizan_ai',
    'https://www.facebook.com/KaizanApp/',
    'https://www.instagram.com/kaizan_ai/',
    'https://www.youtube.com/@kaizan-ai',
    'https://www.linkedin.com/company/70937532/',
    'https://www.crunchbase.com/organization/kaizan',
]


def ld_organization() -> dict:
    return {
        '@type': 'Organization',
        '@id': LD_ORG_ID,
        'name': 'Kaizan',
        'url': 'https://kaizan.ai/',
        'logo': {'@type': 'ImageObject', 'url': LD_LOGO, 'width': 1200, 'height': 1200},
        'foundingDate': '2022',
        'foundingLocation': {'@type': 'Place', 'address': {
            '@type': 'PostalAddress', 'addressLocality': 'London', 'addressCountry': 'GB'}},
        'founder': [{'@type': 'Person', 'name': 'Glen Calvert'},
                    {'@type': 'Person', 'name': 'Pravin Paratey'}],
        'contactPoint': {'@type': 'ContactPoint', 'email': 'hello@kaizan.ai',
                         'contactType': 'customer support'},
        'sameAs': LD_SAMEAS,
    }


def ld_website() -> dict:
    return {'@type': 'WebSite', '@id': 'https://kaizan.ai/#website', 'name': 'Kaizan',
            'url': 'https://kaizan.ai/', 'inLanguage': LD_LANG,
            'publisher': {'@id': LD_ORG_ID}}


# Homepage only. The G2 rating is shown on the page (see .kz-g2-rating) and must stay in step with it.
LD_HOME_OFFER = {'@type': 'Offer', 'price': '0', 'priceCurrency': 'USD',
                 'description': 'Available on quote request'}
LD_G2_RATING = {'@type': 'AggregateRating', 'ratingValue': '4.9', 'reviewCount': '4', 'bestRating': '5',
                'url': 'https://www.g2.com/products/kaizan/reviews'}


def ld_software(description: str, offers: list | dict | None = None, rating: dict | None = None) -> dict:
    node = {'@type': 'SoftwareApplication', '@id': 'https://kaizan.ai/#software',
            'name': 'Kaizan', 'applicationCategory': 'BusinessApplication',
            'operatingSystem': 'Web', 'description': description,
            'url': 'https://kaizan.ai/product/', 'publisher': {'@id': LD_ORG_ID},
            'applicationSubCategory': 'Client success software',
            'audience': {'@type': 'BusinessAudience',
                         'audienceType': 'Digital agencies, consultancies and professional services firms '
                                         'with high-touch, ongoing client relationships',
                         'numberOfEmployees': {'@type': 'QuantitativeValue', 'minValue': 150,
                                               'description': '150 to 10,000+ employees'}}}
    if offers:
        node['offers'] = offers
    if rating:
        node['aggregateRating'] = rating
    return node


def ld_webpage(name: str, description: str, kind: str = 'WebPage', **extra) -> dict:
    node = {'@type': kind, '@id': LD_PAGE + '#webpage', 'url': LD_PAGE, 'name': name,
            'description': description, 'inLanguage': LD_LANG,
            'isPartOf': {'@id': 'https://kaizan.ai/#website'},
            'publisher': {'@id': LD_ORG_ID}, 'dateModified': None}
    node.update(extra)
    if node.get('dateModified') is None:   # pages with no known publish date
        node.pop('dateModified', None)
    return node


def ld_faq_entities(qa_pairs) -> list:
    return [{'@type': 'Question', 'name': q,
             'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in qa_pairs]


LD_AUTHOR_ID = 'https://kaizan.ai/#james-caples'


def ld_author_person() -> dict:
    """The one blog author (James Caples, Client Success Manager). The @id resolves to the
    element id="james-caples" on the homepage."""
    return {'@type': 'Person', '@id': LD_AUTHOR_ID, 'name': 'James Caples',
            'jobTitle': 'Client Success Manager',
            'worksFor': {'@id': LD_ORG_ID},
            'workLocation': {'@type': 'Place', 'address': {
                '@type': 'PostalAddress', 'addressLocality': 'London', 'addressCountry': 'GB'}},
            'sameAs': ['https://www.linkedin.com/in/james-caples/']}


def _plain_text(html_fragment: str) -> str:
    """Visible text of an HTML fragment: tags dropped, entities decoded, whitespace collapsed."""
    import html as _h
    return re.sub(r'\s+', ' ', _h.unescape(re.sub(r'<[^>]+>', ' ', html_fragment))).strip()


def _heading_blocks(body: str) -> list:
    """[(level, heading text, html up to the next heading)] for a rendered post body."""
    parts = re.split(r'<h([1-6])[^>]*>(.*?)</h\1>', body, flags=re.S)
    return [(int(parts[i]), _plain_text(parts[i + 1]), parts[i + 2]) for i in range(1, len(parts) - 2, 3)]


def ld_breadcrumb(post: dict) -> dict:
    label = blog.TOPICS.get(post['topic'], (post['topic'],))[0]
    trail = [('Home', LD_ROOT + '/'), ('Blog', LD_ROOT + '/blog/'),
             (label, f"{LD_ROOT}/blog/{post['topic']}/"), (post['title'], LD_PAGE)]
    return {'@type': 'BreadcrumbList', '@id': LD_PAGE + '#breadcrumb',
            'itemListElement': [{'@type': 'ListItem', 'position': i, 'name': n, 'item': u}
                                for i, (n, u) in enumerate(trail, 1)]}


def ld_howto(post: dict):
    """HowTo from steps that are visible in the post. Frontmatter `howto: <name>` switches it on;
    steps are the numbered headings ("1. ...") or, with `howto_section: <H2 text>`, the H3s under that H2."""
    name = post.get('howto')
    if not name:
        return None
    sec, steps, inside = post.get('howto_section'), [], False
    for lvl, text, content in _heading_blocks(post.get('body', '')):
        if sec:
            if lvl == 2:
                inside = (text == sec)
            elif inside and lvl == 3:
                steps.append((text, content))
        elif lvl in (2, 3) and re.match(r'^\d+\.\s', text):
            steps.append((re.sub(r'^\d+\.\s*', '', text), content))
    if len(steps) < 2:
        return None
    return {'@type': 'HowTo', '@id': LD_PAGE + '#howto', 'name': name, 'inLanguage': LD_LANG,
            'mainEntityOfPage': {'@id': LD_PAGE},
            'step': [{'@type': 'HowToStep', 'position': i, 'name': n, 'text': _plain_text(c)}
                     for i, (n, c) in enumerate(steps, 1)]}


def ld_post_faq(post: dict):
    """FAQPage from a visible FAQ section: an H2 starting "Frequently asked questions" (or "FAQ"),
    each H3 a question and the text under it the answer. Wording is taken from the page itself."""
    pairs, inside = [], False
    for lvl, text, content in _heading_blocks(post.get('body', '')):
        if lvl == 2:
            inside = bool(re.match(r'^(frequently asked questions|faqs?\b)', text, re.I) or re.search(r'\b(frequently asked questions|faqs?)\s*$', text, re.I))
        elif inside and lvl == 3:
            # Rendered accordions put the answer in <div class="kz-faq-a">; take only that, so the "+"
            # toggle icon and any text after the last item (a closing CTA) stay out of the schema.
            m = re.search(r'<div class="kz-faq-a">(.*?)</div></details>', content, re.S)
            pairs.append((text, _plain_text(m.group(1) if m else content)))
    if not pairs:
        return None
    return {'@type': 'FAQPage', '@id': LD_PAGE + '#faq', 'inLanguage': LD_LANG,
            'mainEntity': ld_faq_entities(pairs)}


VIDEO_UPLOAD_DATE = '2026-11-16'   # Maria confirmed: every video is dated 16 November 2026


def video_ld(post: dict) -> dict | None:
    """VideoObject for a post's YouTube video (frontmatter: youtube, video_title, video_description,
    video_duration). The upload date is the confirmed 2026-11-16, not YouTube's."""
    vid = post.get('youtube')
    if not vid:
        return None
    node = {'@type': 'VideoObject', '@id': f"{LD_PAGE}#video",
            'name': post.get('video_title') or post['title'],
            'description': post.get('video_description') or post.get('excerpt') or post['title'],
            'thumbnailUrl': [f'https://i.ytimg.com/vi/{vid}/maxresdefault.jpg'],
            'uploadDate': VIDEO_UPLOAD_DATE,
            'contentUrl': f'https://www.youtube.com/watch?v={vid}',
            'embedUrl': f'https://www.youtube-nocookie.com/embed/{vid}',
            'inLanguage': LD_LANG, 'publisher': {'@id': LD_ORG_ID}}
    if post.get('video_duration'):
        node['duration'] = post['video_duration']
    return node


def recording_btn(post: dict) -> str:
    """A clear button under the cover linking to the post's recording (frontmatter: recording)."""
    url = post.get('recording')
    if not url:
        return ''
    return (f'<p class="kz-post-recording"><a class="kz-hero-pill kz-watch-btn" href="{E(url)}" '
            f'target="_blank" rel="noopener"><span class="kz-watch-btn-ic" aria-hidden="true"></span>'
            f'Watch the webinar recording</a></p>')


def youtube_embed(post: dict) -> str:
    """Lazy-loaded YouTube embed (privacy-enhanced domain) placed at the top of the post body."""
    vid = post.get('youtube')
    if not vid:
        return ''
    title = post.get('video_title') or post['title']
    return (f'<figure class="kz-post-yt" id="watch"><div class="kz-post-yt-frame">'
            f'<iframe src="https://www.youtube-nocookie.com/embed/{vid}" title="{E(title)}" loading="lazy" '
            f'allow="accelerometer; encrypted-media; picture-in-picture" referrerpolicy="strict-origin-when-cross-origin" '
            f'allowfullscreen></iframe></div><figcaption>{E(title)}</figcaption></figure>')


def blog_extra_ld(post: dict, nodes: list) -> list:
    """BreadcrumbList (unless hand-authored), plus HowTo / FAQPage derived from visible content."""
    for n in nodes:   # every video on the site carries the confirmed upload date
        if n.get('@type') == 'VideoObject':
            n['uploadDate'] = VIDEO_UPLOAD_DATE
    nodes = list(nodes)
    if post.get('youtube') and not any(n.get('@id') == f"{LD_PAGE}#video" for n in nodes):
        nodes.append(video_ld(post))
    have = {n.get('@type') for n in nodes}
    extra = []
    if 'BlogPosting' not in have and 'Article' not in have:
        extra += [ld_blogposting(post)] + ([] if any(n.get('@id') == LD_AUTHOR_ID for n in nodes) else [ld_author_person()])
    if 'BreadcrumbList' not in have:
        extra.append(ld_breadcrumb(post))
    for fn, kind in ((ld_howto, 'HowTo'), (ld_post_faq, 'FAQPage')):
        if kind not in have:
            n = fn(post)
            if n:
                extra.append(n)
    return nodes + extra


def ld_blogposting(post: dict) -> dict:
    node = {'@type': 'BlogPosting', '@id': LD_PAGE + '#article', 'url': LD_PAGE,
            'mainEntityOfPage': {'@type': 'WebPage', '@id': LD_PAGE},
            'headline': post['title'], 'description': post.get('meta_description') or post.get('excerpt', ''),
            'inLanguage': LD_LANG,
            'author': {'@id': LD_AUTHOR_ID},
            'publisher': {'@id': LD_ORG_ID}, 'isPartOf': {'@id': LD_ROOT + '/blog/'}}
    if post.get('cover_asset'):
        node['image'] = f"https://kaizan.ai/assets/img/{post['cover_asset']}"
    if post.get('tags'):
        node['keywords'] = ', '.join(str(t) for t in post['tags'])
    return node


LD_ROOT = '@@ROOT@@'


def blog_schema_nodes(post: dict) -> list:
    """Hand-authored schema.jsonld nodes for a post, with the site-wide Organization/WebSite
    dropped (ld_script adds the full versions), and datePublished/dateModified/headline kept in
    step with the post's frontmatter."""
    nodes = []
    # Comparison posts list tools (competitors and Kaizan). Google requires offers and
    # aggregateRating/review on SoftwareApplication, and we hold no verifiable data for those, so
    # drop those nodes and let the post's ItemList name the tools without product claims.
    dropped = {n.get('@id') for n in post['schema_nodes'] if n.get('@type') == 'SoftwareApplication'}
    for n in post['schema_nodes']:
        if n.get('@id') in (LD_ORG_ID, 'https://kaizan.ai/#website') or n.get('@type') == 'SoftwareApplication':
            continue
        if n.get('@type') == 'ItemList':
            for li in n.get('itemListElement', []):
                if isinstance(li.get('item'), dict) and li['item'].get('@id') in dropped:
                    del li['item']
        n = json.loads(json.dumps(n).replace('@@TITLE@@', post['title'].replace('\\', '\\\\').replace('"', '\\"')))
        if n.get('@type') == 'Person' and n.get('@id') in ('https://kaizan.ai/#pravin-paratey',
                                                            'https://kaizan.ai/#lia-grant', 'https://kaizan.ai/#glen-calvert'):
            continue   # the blog has one author, James Caples
        if n.get('@type') == 'BlogPosting':
            n['author'] = {'@id': LD_AUTHOR_ID}
            if not n.get('image') and post.get('cover_asset'):
                n['image'] = [f"https://kaizan.ai/assets/img/{post['cover_asset']}"]
        for k in ('datePublished', 'dateModified'):   # no dates in schema
            n.pop(k, None)
        nodes.append(n)
    if not any(n.get('@id') == LD_AUTHOR_ID for n in nodes):
        nodes.append(ld_author_person())
    return nodes


def ld_script(nodes: list, ident: str = '') -> str:
    """One <script type="application/ld+json"> carrying an @graph. The Organization
    node is always included so every @id reference resolves within the page."""
    graph = [ld_organization()] + [n for n in nodes if n]
    if not any(n.get('@type') == 'WebSite' for n in graph):
        graph.insert(1, ld_website())
    data = {'@context': 'https://schema.org', '@graph': graph}
    attr = f' data-kz-ld="{ident}"' if ident else ''
    return f'<script type="application/ld+json"{attr}>{json.dumps(data, ensure_ascii=False)}</script>'


def page_head(title: str, depth: int, description: str = '', extra_head: str = '', brand: bool = True) -> str:
    p = relpath(depth)
    desc = description or 'Kaizan: client super intelligence for professional services firms.'
    # Content-hash cache busting: the query changes only when the file does,
    # so caches stay warm between deploys but refresh immediately on change.
    # (Previously disabled, which left visitors on stale CSS/JS after deploys.)
    tokens_v = asset_v('assets/css/tokens.css')
    # tokens.css is ~2 KB: inline it so it isn't a separate render-blocking request.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import minify as _minify
    tokens_inline = _minify.minify_css((ROOT / 'assets' / 'css' / 'tokens.css').read_text(encoding='utf-8'))
    site_css_v = asset_v('assets/css/site.css')
    site_js_v = asset_v('assets/js/site.js')
    consent_js_v = asset_v('assets/js/consent.js')
    return dedent(f'''\
        <!doctype html>
        <html lang="en">
        <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        {gtm_head_snippet()}
        <title>{E(title)}{' · Kaizan' if brand else ''}</title>
        <meta name="description" content="{E(desc)}">
        <link rel="icon" type="image/png" sizes="32x32" href="{p}assets/img/favicon-32x32.png{asset_v('assets/img/favicon-32x32.png')}">
        <link rel="icon" type="image/png" sizes="16x16" href="{p}assets/img/favicon-16x16.png{asset_v('assets/img/favicon-16x16.png')}">
        <link rel="apple-touch-icon" sizes="180x180" href="{p}assets/img/apple-touch-icon.png{asset_v('assets/img/apple-touch-icon.png')}">
        <link rel="mask-icon" href="{p}assets/img/safari-pinned-tab.svg" color="#FFB900">
        <style>{tokens_inline}</style>
        <link rel="stylesheet" href="{p}assets/css/site.css{site_css_v}">
        <script defer src="{p}assets/js/site.js{site_js_v}"></script>
        {extra_head}
        <!-- HubSpot's own direct tracking script loads only after cookie
             consent for Marketing (see assets/js/consent.js), which also
             sends Consent Mode updates for GTM's own tags. -->
        <script defer src="{p}assets/js/consent.js{consent_js_v}"></script>
        </head>
        <body>
        <div class="kz-page">
        <main class="kz-main">
        ''')


def cookie_consent_html() -> str:
    """Cookie consent dialog markup (Consent / Details / About tabs, per-
    category toggles). Behavior lives in assets/js/consent.js, styles in
    assets/css/site.css (.cb-* rules) - both loaded by page_head() on every
    page, so this only needs to emit the dialog itself."""
    return '''
<div class="cb-overlay" id="cb-overlay" hidden>
  <div class="cb-dialog" id="cb-dialog" role="dialog" aria-modal="true" aria-labelledby="cb-title" tabindex="-1">
    <div class="cb-head">
      <span class="cb-logo-lockup"><img class="cb-logo-icon" src="https://kaizan.ai/assets/img/kaizan-icon.png" alt="" width="36" height="36"><img class="cb-logo-img" src="https://kaizan.ai/assets/img/kaizan-logo.png" alt="Kaizan" width="135" height="24"></span>
    </div>

    <div class="cb-tabs" role="tablist" aria-label="Cookie preferences">
      <button class="cb-tab" role="tab" data-tab="consent" aria-selected="true">Consent</button>
      <button class="cb-tab" role="tab" data-tab="details" aria-selected="false" tabindex="-1">Details</button>
      <button class="cb-tab" role="tab" data-tab="about" aria-selected="false" tabindex="-1">About</button>
    </div>

    <div class="cb-body">
      <section data-panel="consent" role="tabpanel">
        <h2 id="cb-title">This website uses cookies</h2>
        <p>We use cookies to keep the site working, to remember your preferences and to understand which pages are useful so we can improve them. You choose which types to allow. <a href="https://kaizan.ai/privacy-policy/" target="_blank" rel="noopener">Read our privacy policy.</a></p>
      </section>

      <section data-panel="details" role="tabpanel" hidden>
        <div class="cb-cat">
          <div class="cb-cat-top">
            <button class="cb-cat-toggle" aria-expanded="true" aria-controls="cd-necessary"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2 4.5 7 9.5l5-5" fill="none" stroke="currentColor" stroke-width="2"/></svg>Necessary <span class="cb-count">12</span></button>
            <label class="cb-switch"><input type="checkbox" checked disabled aria-label="Necessary cookies, always on"><span></span></label>
          </div>
          <p class="cb-cat-desc" id="cd-necessary">These cookies keep the site working, for example by remembering your consent choice and keeping forms secure. The site can't work properly without them.</p>
        </div>
        <div class="cb-cat">
          <div class="cb-cat-top">
            <button class="cb-cat-toggle" aria-expanded="true" aria-controls="cd-preferences"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2 4.5 7 9.5l5-5" fill="none" stroke="currentColor" stroke-width="2"/></svg>Preferences <span class="cb-count">3</span></button>
            <label class="cb-switch"><input type="checkbox" data-cat="preferences" aria-label="Preferences cookies"><span></span></label>
          </div>
          <p class="cb-cat-desc" id="cd-preferences">These remember choices you make, like your language or region, so the site feels familiar next time you visit.</p>
        </div>
        <div class="cb-cat">
          <div class="cb-cat-top">
            <button class="cb-cat-toggle" aria-expanded="true" aria-controls="cd-statistics"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2 4.5 7 9.5l5-5" fill="none" stroke="currentColor" stroke-width="2"/></svg>Statistics <span class="cb-count">5</span></button>
            <label class="cb-switch"><input type="checkbox" data-cat="statistics" aria-label="Statistics cookies"><span></span></label>
          </div>
          <p class="cb-cat-desc" id="cd-statistics">These collect anonymous information about how visitors use the site, so we can see what works and fix what doesn't.</p>
        </div>
        <div class="cb-cat">
          <div class="cb-cat-top">
            <button class="cb-cat-toggle" aria-expanded="true" aria-controls="cd-marketing"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2 4.5 7 9.5l5-5" fill="none" stroke="currentColor" stroke-width="2"/></svg>Marketing <span class="cb-count">8</span></button>
            <label class="cb-switch"><input type="checkbox" data-cat="marketing" aria-label="Marketing cookies"><span></span></label>
          </div>
          <p class="cb-cat-desc" id="cd-marketing">These measure how well our campaigns perform and show you relevant ads on other websites.</p>
        </div>
      </section>

      <section data-panel="about" role="tabpanel" hidden>
        <p>Cookies are small text files that websites store on your device. Some are essential; others help us remember your settings or understand how the site is used.</p>
        <p>Your choice is remembered for this browser. You can change or withdraw it at any time using <strong>Cookie settings</strong> in the page footer.</p>
        <p>For details on who we share data with and how long we keep it, see our <a href="https://kaizan.ai/privacy-policy/" target="_blank" rel="noopener">privacy policy</a>.</p>
      </section>
    </div>

    <div class="cb-foot" data-foot="consent">
      <button class="cb-btn fill" data-act="reject">Reject all</button>
      <button class="cb-btn line" data-act="manage">Manage cookies &rsaquo;</button>
      <button class="cb-btn fill" data-act="accept">Allow all cookies</button>
    </div>
    <div class="cb-foot" data-foot="details" hidden>
      <button class="cb-btn fill" data-act="reject">Reject all</button>
      <button class="cb-btn line" data-act="selection">Allow selection</button>
      <button class="cb-btn fill" data-act="accept">Allow all cookies</button>
    </div>
  </div>
</div>
'''


def page_foot() -> str:
    # No GTM <noscript> iframe: its pageview pixel can't be gated by
    # Consent Mode the way the tag-level checks in the container can.
    return ('</main>\n</div>\n' +
            cookie_consent_html() +
            '</body>\n</html>\n')


# ── UK currency note ───────────────────────────────────────────────────
# Vendor prices in these posts are quoted in USD. The UK build adds an approximate
# sterling figure after each dollar amount; the US build is untouched. One rate and
# one date for the whole site: update both here (ECB reference rate via frankfurter.dev).
FX_USD_PER_GBP = 1.3019
FX_RATE_DATE = '2 December 2026'
FX_UK_POSTS = set()  # run 8: no currency conversion; competitor prices stay as published


def _gbp_label(amount: float) -> str:
    if amount >= 1000:
        from math import floor, log10
        step = 10 ** (floor(log10(amount)) - 2)
        amount = round(amount / step) * step
    else:
        amount = round(amount)
    return f'{int(amount):,}'


def uk_usd_to_gbp(html: str) -> str:
    """Append '(about £Y)' after each $X in the article body of a UK post, plus one conversion note."""
    start = html.find('<article class="kz-essay kz-post"')
    end = html.find('</article>', start)
    if start < 0 or end < 0:
        return html
    body = html[start:end]
    pat = re.compile(r'\$(\d+(?:,\d{3})*(?:\.\d+)?)([kKM]?)(?![\w])(?! \(about £)')
    count = [0]

    def conv(m):
        raw, suf = m.group(1), m.group(2)
        usd = float(raw.replace(',', ''))
        mult = {'k': 1e3, 'K': 1e3, 'M': 1e6, '': 1}[suf]
        gbp = usd * mult / FX_USD_PER_GBP
        if suf:
            from math import floor, log10
            val = gbp / mult
            step = 10 ** (floor(log10(val)) - 1) if val >= 10 else 0.1
            label = f'{round(val / step) * step:g}{suf}'
        else:
            label = _gbp_label(gbp)
        count[0] += 1
        return f'{m.group(0)} (about £{label})'

    out, skip = [], 0
    for part in re.split(r'(<[^>]+>)', body):
        if part.startswith('<'):
            tag = re.match(r'<(/?)(script|style|code|pre)\b', part, re.I)
            if tag:
                skip += -1 if tag.group(1) else 1
            out.append(part)
        else:
            out.append(part if skip > 0 else pat.sub(conv, part))
    if not count[0]:
        return html
    body = ''.join(out)
    note = (f'<p class="kz-fx-note"><em>Prices are quoted in US dollars by the vendors. Sterling figures are approximate, '
            f'converted at £1 = ${FX_USD_PER_GBP:.2f} on {FX_RATE_DATE}.</em></p>')
    i = body.find('</p>')
    body = body[:i + 4] + note + body[i + 4:] if i >= 0 else body
    return html[:start] + body + html[end:]


def nav_html(depth: int, active: str | None = None, with_mega: bool = True) -> str:
    p = relpath(depth)
    items_html = []
    if active == 'Blog':
        active = 'Resources'   # the blog lives under Resources in the nav
    for label, target in NAV:
        # Personas dropdown: hover-triggered, single column, absolute URLs.
        if target == '__personas_dropdown__':
            persona_links = '\n'.join(
                f'<a class="kz-mega-link" href="/for/{slug}/">{E(name)}</a>'
                for slug, name in PERSONA_LIST
            )
            items_html.append(
                '<span class="kz-mega-wrap" data-mega-menu '
                'style="position:relative;display:inline-block;">'
                '<button type="button" class="kz-mega-trigger" aria-expanded="false" aria-haspopup="true">'
                f'{E(label)} <span class="kz-mega-caret">▾</span></button>'
                '<div class="kz-mega-panel kz-mega-panel--simple" role="menu">'
                f'{persona_links}'
                '</div></span>'
            )
            continue
        # Absolute paths (starting with /) bypass the depth prefix so e.g.
        # the Home link stays as "/" on every page.
        href = target if target.startswith('/') else p + target
        cls = ' class="is-active" aria-current="page"' if active == label else ''
        if label == 'Product' and with_mega:
            # Simple hover dropdown listing PRODUCT_MENU (Overview, Integrations).
            # The full mega-menu below stays disabled until the other sub-pages
            # exist; to re-enable it, restore the block in the triple-quoted
            # comment and drop this branch.
            links = '\n'.join(
                f'<a class="kz-drop-link" href="{p}{tgt}">{E(lbl)}</a>'
                for lbl, tgt in PRODUCT_MENU
            )
            trigger_cls = ('kz-mega-trigger is-active'
                           if active in ('Product', 'Integrations')
                           else 'kz-mega-trigger')
            # Keeps its href to /product/ so the trigger is still a real link
            # (and works on mobile, where the panel renders inline).
            items_html.append(f'''
              <span class="kz-mega-wrap" data-mega-menu style="position:relative;display:inline-block;">
                <a class="{trigger_cls}" href="{E(href)}" aria-expanded="false" aria-haspopup="true"{' aria-current="page"' if active in ('Product', 'Integrations') else ''}>
                  Product <span class="kz-mega-caret">▾</span>
                </a>
                <div class="kz-mega-panel kz-drop-panel" role="menu">
                  {links}
                </div>
              </span>''')
            _PRODUCT_MEGA_DISABLED = '''
              <span class="kz-mega-wrap" data-mega-menu style="position:relative;display:inline-block;">
                <a href="{E(href)}"{cls} class="kz-mega-trigger" aria-expanded="false">
                  Product <span class="kz-mega-caret">▾</span>
                </a>
                <div class="kz-mega-panel" role="menu">
                  <div>
                    <a href="{p}product/" class="kz-mega-cta-row">Explore the Kaizan software <span class="arrow"><svg width="11" height="11" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" style="display:inline-block;vertical-align:-1px"><path d="M3 9L9 3M4 3h5v5"/></svg></span></a>
                    <div class="kz-mega-cols">
                      <div>
                        <div class="kz-mega-label">Applications</div>
                        <a class="kz-mega-link" href="{p}product/#client-overview"><span class="glyph is-yellow">K</span>Client overview</a>
                        <a class="kz-mega-link" href="{p}product/#care"><span class="glyph is-yellow">K</span>CARE</a>
                        <a class="kz-mega-link" href="{p}product/#chatbot"><span class="glyph is-yellow">K</span>Chatbot</a>
                        <a class="kz-mega-link" href="{p}product/#client-360"><span class="glyph is-yellow">K</span>Client 360</a>
                      </div>
                      <div>
                        <div class="kz-mega-label">Foundation</div>
                        <a class="kz-mega-link" href="{p}integrations/"><span class="glyph is-mute">•</span>Integrations</a>
                        <a class="kz-mega-link" href="{p}security/"><span class="glyph is-mute">•</span>Trust &amp; Security</a>
                        <a class="kz-mega-link" href="{p}blog/"><span class="glyph is-mute">•</span>Blog</a>
                        <div class="kz-mega-label" style="margin-top:18px;">Partners</div>
                        <a class="kz-mega-link" href="{p}case-studies/"><span class="glyph is-mute">•</span>Case studies</a>
                      </div>
                    </div>
                  </div>
                  <aside class="kz-mega-side">
                    <div>
                      <h4>Take a self-guided tour</h4>
                      <a href="{p}product/">Start tour now →</a>
                    </div>
                    <div class="kz-mega-mini">
                      <div class="kz-mega-mini-head"><span>CARE · Acme Creative</span><span class="v">87 ↑</span></div>
                      <div class="kz-mega-mini-row"><span>Coverage</span><span class="v">9/12</span></div>
                      <div class="kz-mega-mini-row"><span>Activity</span><span class="v">+24%</span></div>
                      <div class="kz-mega-mini-row"><span>Relationship</span><span class="v">warm</span></div>
                      <div class="kz-mega-mini-row"><span>Expansion</span><span class="v">£82k</span></div>
                    </div>
                  </aside>
                </div>
              </span>'''
        elif label == 'Resources' and with_mega:
            links = '\n'.join(
                f'<a class="kz-drop-link" href="{p}{tgt}">{E(lbl)}</a>'
                for lbl, tgt, gl in RESOURCES_MENU
            )
            trigger_cls = 'kz-mega-trigger is-active' if active == label else 'kz-mega-trigger'
            # No href: the trigger only opens the dropdown (matches By role).
            items_html.append(f'''
              <span class="kz-mega-wrap" data-mega-menu style="position:relative;display:inline-block;">
                <button type="button" class="{trigger_cls}" aria-expanded="false" aria-haspopup="true"{' aria-current="page"' if active == label else ''}>
                  Resources <span class="kz-mega-caret">▾</span>
                </button>
                <div class="kz-mega-panel kz-drop-panel" role="menu">
                  {links}
                </div>
              </span>''')
        else:
            items_html.append(f'<a href="{E(href)}"{cls}>{E(label)}</a>')

    return f'''<header class="kz-nav" role="banner">
      <a class="kz-nav-logo" href="/">
        <img class="icon" src="{p}assets/img/kaizan-icon.png{asset_v('assets/img/kaizan-icon.png')}" alt="" width="44" height="44">
        <img class="word" src="{p}assets/img/kaizan-logo.png" alt="Kaizan" width="147" height="26">
      </a>
      <nav class="kz-nav-links" aria-label="Primary">
        {''.join(items_html)}
      </nav>
      <div class="kz-nav-cta">
        <a class="kz-btn kz-btn-ghost kz-nav-login" href="https://app.kaizan.ai/">Login</a>
        <a class="kz-btn kz-btn-yellow" href="/demo/">Book a demo</a>
        <button class="kz-nav-toggle" aria-label="Open menu" type="button"><span class="bar"></span></button>
      </div>
    </header>
    '''


def footer_html(depth: int) -> str:
    p = relpath(depth)
    cols = [
        ('Product', [('Overview', f'{p}product/'),
                     # TODO: re-enable "Sandbox" once the sandbox experience is ready.
                     # ('Sandbox', f'{p}product/'),
                     ('Integrations', f'{p}integrations/'), ('Security', f'{p}security/')]),
        ('For', [('Account Manager', f'{p}for/account-manager/'),
                 ('Project Manager', f'{p}for/project-manager/'),
                 ('Leadership', f'{p}for/leadership/'),
                 ('New Business', f'{p}for/new-business/')]),
        ('Company', [('About', f'{p}about/'),
                     # TODO: re-enable "Careers", "Insights", "Clients" once that content is ready.
                     # ('Careers', f'{p}careers/'),
                     ('Security', f'{p}security/'),
                     ('Videos', f'{p}videos/'),
                     # ('Insights', f'{p}insights/'),
                     # ('Case studies', f'{p}case-studies/'),
                     ('FAQ', f'{p}faq/')]),
        ('Get in touch', [('Book a demo', '/demo/'), ('Login', 'https://app.kaizan.ai/'),
                          ('Contact', 'mailto:hello@kaizan.ai'),
                          ('LinkedIn', 'https://www.linkedin.com/company/kaizan')]),
    ]
    cols_html = []
    for title, links in cols:
        anchors = '\n'.join(f'<a href="{E(href)}">{E(label)}</a>' for label, href in links)
        cols_html.append(f'<div class="col"><h4>{E(title)}</h4>{anchors}</div>')

    # Newsletter signup: same Mailchimp audience as the July coffee campaign
    # (MC_POST / MC_JSON). Tagged "newsletter", never "july-coffee", which fires
    # the voucher automation. The job-role dropdown (ROLE merge field, same
    # choices as the July form) slides open once the email box is used.
    # site.js initNewsletter submits it via JSONP.
    role_options = '<option value="">Select your role…</option>' + ''.join(
        f'<option>{E(name)}</option>' for _, name in PERSONA_LIST) + '<option>Other</option>'
    # Hidden attribution fields from the Mailchimp embed (audience 40f0f855d8).
    # Merge tags differ from TRIAL_UTM_FIELDS (UTMANGLE / UTMADGROUP here).
    nl_utm = '\n          '.join(
        f'<input type="hidden" name="{tag}" id="kz-nl-{tag}" value="" data-utm="{param}">'
        for tag, param in NEWSLETTER_UTM_FIELDS)
    newsletter = f'''<div class="kz-footer-news">
        <div class="kz-footer-news-copy">
          <span class="kz-footer-news-icon" aria-hidden="true"><svg width="22" height="22" viewBox="0 0 24 24" fill="none"><rect x="3" y="5" width="18" height="14" rx="2.5" stroke="#000" stroke-width="2"/><path d="M4 7l8 6 8-6" stroke="#000" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
          <h3 class="kz-news-h">Get the Kaizan <span class="kz-y">newsletter</span></h3>
          <p><strong>What’s really happening inside client relationships.</strong><br>
          Benchmarks from real account data, playbooks from teams that keep clients longer, and practical AI for client service.</p>
        </div>
        <form class="kz-footer-news-form" action="{MC_POST}" method="post" target="_blank"
              data-mc-json="{MC_JSON}" data-newsletter novalidate>
          <div class="kz-footer-news-row">
            <label class="kz-sr-only" for="kz-nl-email">Work email</label>
            <input id="kz-nl-email" name="EMAIL" type="email" placeholder="you@company.com" autocomplete="email" required>
            <button type="submit" name="subscribe" class="kz-btn kz-btn-yellow">Subscribe</button>
          </div>
          <div class="kz-footer-news-role" data-newsletter-role>
            <label for="kz-nl-role">Your job role</label>
            <select id="kz-nl-role" name="ROLE" required>{role_options}</select>
          </div>
          {''.join(f'<input type="hidden" name="{NEWSLETTER_MC_FIELD_NAMES.get(tag, tag)}" value="" data-utm="{param}">' for tag, param in TRIAL_UTM_FIELDS)}
          <input type="hidden" name="tags" value="{NEWSLETTER_MC_TAGS}">
          <!-- Mailchimp bot-prevention field, keep, do not remove -->
          <div style="position:absolute;left:-5000px;" aria-hidden="true">
            <input type="text" name="{MC_HONEYPOT}" tabindex="-1" value="">
          </div>
          <p class="kz-footer-news-msg" role="status" aria-live="polite" hidden></p>
          <p class="kz-consent kz-consent--dark">You can unsubscribe at any time. See our <a href="{p}privacy-policy/">Privacy Policy</a>.</p>
        </form>
      </div>'''

    return f'''<footer class="kz-footer">
      {newsletter}
      <div class="kz-footer-grid">
        <div class="kz-footer-brand logo-light">
          <a class="kz-nav-logo" href="/">
            <img class="icon" src="{p}assets/img/kaizan-icon.png{asset_v('assets/img/kaizan-icon.png')}" alt="">
            <img class="word" src="{p}assets/img/kaizan-logo.png" alt="Kaizan" width="147" height="26">
          </a>
          <p class="blurb">Client success software for agencies, consultancies and professional services firms.</p>
          <p class="footer-address">Covent Garden, London · Madison Avenue, New York</p>
        </div>
        {''.join(cols_html)}
      </div>
      <div class="kz-footer-bot">
        <span>© 2026 Kaizan Ltd. · <a class="kz-locale-switch" data-locale-switch href="/us/" hidden>View US site</a></span>
        <span>
          <a href="{p}privacy-policy/">Privacy</a> ·
          <a href="{p}license-agreement/">Terms</a> ·
          <a href="{p}cookie-policy/">Cookies</a> ·
          <a href="{p}data-processing-agreement/">DPA</a> ·
          <a href="#" data-cookie-settings>Cookie settings</a>
        </span>
      </div>
    </footer>'''


def _png_dims(path):
    """(width, height) from a PNG header, or None (SVGs / other formats)."""
    import struct
    try:
        with open(path, 'rb') as fh:
            head = fh.read(24)
        if head[:8] == b'\x89PNG\r\n\x1a\n':
            return struct.unpack('>II', head[16:24])
        if str(path).endswith('.svg'):
            m = re.search(r'viewBox="[\d.\s-]*?([\d.]+)\s+([\d.]+)"', Path(path).read_text(errors='ignore'))
            if m:
                return round(float(m.group(1))), round(float(m.group(2)))
    except OSError:
        pass
    return None


def marquee_html(items, depth: int = 0):
    """Render the scrolling logo wall.

    Items may be:
      • a plain string  → rendered as text
      • a dict with `file` key → rendered as <img> from assets/img/clients/
      • a dict with only `name` → rendered as text fallback
    Triple-runs the list so the CSS marquee animation loops seamlessly.
    """
    p = relpath(depth)

    def render_one(x):
        if isinstance(x, str):
            return f'<span class="kz-marquee-text">{E(x)}</span>'
        name = x.get('name', '')
        if 'file' in x and x['file']:
            src = f'{p}assets/img/clients/{x["file"]}'
            # `detail` logos keep their grey shades (skip the black silhouette)
            # because they're layered marks that read as a blob when flattened;
            # they also render a touch larger so the detail is readable.
            treat = x.get('treat')  # 'detail' (AMS mark) | 'soft' (Gifta badge) | 'light' (heavy wordmarks)
            img_cls = f' is-{treat}' if treat else ''
            span_cls = ' kz-marquee-logo--lg' if x.get('big') else ''
            # Optional per-logo height (px) and vertical nudge (dy px) for fine
            # optical balancing/alignment.
            rules = []
            # As a CSS variable (not a fixed height) so the stylesheet can scale
            # every logo proportionally on phones.
            if x.get('h'):  rules.append(f'--h:{int(x["h"])}px')
            if x.get('dy'): rules.append(f'transform:translateY({int(x["dy"])}px)')
            style = f' style="{";".join(rules)}"' if rules else ''
            dims = _png_dims(ROOT / 'assets' / 'img' / 'clients' / x['file'])
            wh = f' width="{dims[0]}" height="{dims[1]}"' if dims else ''
            # Eager, not lazy: the strip slides via a CSS transform, which iOS Safari
            # doesn't count as scrolling into view, so lazy logos never loaded (gaps,
            # and the loop jumped as late logos widened the track).
            return (f'<span class="kz-marquee-logo{span_cls}"{style}>'
                    f'<img class="kz-marquee-img{img_cls}" src="{E(src)}" alt="{E(name)}"{wh} decoding="async">'
                    f'</span>')
        return f'<span class="kz-marquee-text">{E(name)}</span>'

    one_run = ''.join(
        f'<span class="kz-marquee-item">{render_one(x)}</span>'
        for x in items
    )
    # Two identical runs + a -50% translate = a seamless loop that scrolls
    # through every logo before repeating. When motion is reduced the animation
    # is off, so we hide run 2 and let run 1 wrap into a static grid - every
    # logo stays visible without scrolling (see site.css).
    run = f'<div class="kz-mq-run">{one_run}</div>'
    return f'''<div class="kz-marquee" aria-hidden="true">
      <div class="kz-marquee-track">{run}{run}</div>
    </div>'''


# Anonymised speakers (run 8). Source of truth: content/blog/ANONYMISATION-MAP.md.
# Any quote from these people that is NOT a "Named cleared" row in the Notion
# Cleared Quotes database is shown as "Job Title, Agency Client X". Names, photos,
# company names and logos are never rendered for them.
ANON_PEOPLE = {
    'Brandon Smith':     ('Managing Director', 'G'),
    'Greg Gifford':      ('Chief Operating Officer', 'H'),
    'Derek Grant':       ('Vice President Operations', 'J'),
    'Gabriella Krite':   ('Managing Partner, Operations', 'K'),
    'Fiona Skilton':     ('Client Services Director', 'L'),
    'Ada Cavalmoretti':  ('Group Account Director', 'M'),
    'Alex Beddoe':       ('Head of Biddable Media', 'N'),
    'Corin Ward':        ('Director of AI', 'O'),
    'Adam Hopkinson':    ('Founder', 'P'),
    'Hannah Carthy':     ('Managing Partner', 'Q'),
    'Mark Raymond':      ('Co-founder', 'R'),
}
# Exact quotes that stay named (Named cleared in Cleared Quotes).
CLEARED_QUOTES = (
    'Kaizan provides a view of the real-time sentiment and service levels across our clients',
    'Our clients expect us to innovate, and they’ve been excited about our use of Kaizan',
    'We’ve seen the sentiment of every client go up',
    'Kaizan really helps us focus in on those opportunities',
)


def anon_for(name, quote=None):
    """(title, letter) when this speaker must be shown anonymised for this quote,
    else None. A quote only stays named if it is on the cleared list."""
    a = ANON_PEOPLE.get(name)
    if not a:
        return None
    if quote and any(quote.replace("'", '’').startswith(c) for c in CLEARED_QUOTES):
        return None
    return a


# Real headshots, keyed by full name. Drop a file in assets/img/people/
# and add an entry here to swap the gradient-initials avatar for a photo.
PEOPLE_PHOTOS = {
    'Mark Raymond':      'mark-raymond.png',
    'Gabriella Krite':   'gabriella-krite.png',
    'Hannah Carthy':     'hannah-carthy.png',
    'Samantha Bessant':  'samantha-bessant.png',
    'Stephen Kerin':     'stephen-kerin.png',
    'Fiona Skilton':     'fiona-skilton.png',
    'Derek Grant':       'derek-grant.png',
    'Brandon Smith':     'brandon-smith.png',
    'Corin Ward':        'corin-ward.png',
    'Adam Hopkinson':    'adam-hopkinson.png',
    'Alex Beddoe':       'alex-beddoe.png',
    'Ada Cavalmoretti':  'ada-cavalmoretti.png',
    'Greg Gifford':      'greg-gifford.png',
}


def portrait(name, role, co=None, tone='warm', size='', layout='', depth=0, photo=None, quote=None, named=False):
    # named=True: always show the real name and photo (the 'What our clients say' carousel).
    anon = None if named else anon_for(name, quote)
    if anon:
        title, letter = anon
        cls = ['kz-portrait', f'tone-{tone}']
        if size: cls.append(f'size-{size}')
        if layout: cls.append(f'layout-{layout}')
        return f'''<div class="{' '.join(cls)}">
      <div class="avatar">{E(letter)}</div>
      <div class="meta">
        <div class="name">{E(title)}, Agency Client {E(letter)}</div>
      </div>
    </div>'''
    initials = ''.join(p[0] for p in name.split()[:2]).upper()
    cls = ['kz-portrait', f'tone-{tone}']
    if size: cls.append(f'size-{size}')
    if layout: cls.append(f'layout-{layout}')
    role_text = role if not co else f'{role}, {co}'
    # `photo` lets a single caller override the shared PEOPLE_PHOTOS mapping
    # (e.g. the product quote uses a head-and-shoulders crop that other pages
    # using the same person's full photo shouldn't get).
    photo = photo or PEOPLE_PHOTOS.get(name)
    if photo:
        cls.append('has-photo')
        src = f'{relpath(depth)}assets/img/people/{photo}'
        avatar_inner = f'<img src="{E(src)}" alt="{E(name)}" loading="lazy">'
    else:
        avatar_inner = E(initials)
    return f'''<div class="{' '.join(cls)}">
      <div class="avatar">{avatar_inner}</div>
      <div class="meta">
        <div class="name">{E(name)}</div>
        <div class="role">{E(role_text)}</div>
      </div>
    </div>'''


def _mock_chrome(url: str, label: str = 'DEMO · fictional data') -> str:
    """Browser-style chrome (red/yellow/green dots + url + demo tag)."""
    return f'''<div class="kz-product-tb">
        <div class="dot" style="background:#FF5F57;"></div>
        <div class="dot" style="background:#FEBC2E;"></div>
        <div class="dot" style="background:#28C840;"></div>
        <div class="url">{E(url)}</div>
        <div class="demo">{E(label)}</div>
      </div>'''


def scene_assistant() -> str:
    """Scene 01 - single workspace / client list."""
    # name, tier, comms, care, trend, ai_total, ai_auto, ai_pending, active
    rows = [
        ('Acme Creative',     'Annual',     32, '7.6', '+0.4',  18, 12, 6, True),
        ('Northwind',         'Gold',       14, '6.2', '−0.3',   9,  6, 3, False),
        ('Stark Industries',  'Annual',     28, '8.1', '+0.5',  15, 14, 1, False),
        ('Hooli',             'Annual',     21, '7.4', '+1.0',  11,  8, 3, False),
        ('Wayne Media',       'Independent', 7, '5.9', 'flat',   4,  4, 0, False),
        ('Pied Piper',        'Bronze',     18, '7.0', '+0.2',   8,  5, 3, False),
    ]
    initials_palette = ['warm','sand','olive','blush','slate','gold']

    def trend_class(t):
        if t.startswith('+'): return 'up'
        if t.startswith('−'): return 'down'
        return 'flat'

    rows_html = '\n'.join(
        f'''<div class="kz-mock-row{" is-active" if active else ""}">
          <div class="kz-mock-row-name">
            <span class="kz-mock-avatar tone-{initials_palette[i % len(initials_palette)]}">
              {E("".join(p[0] for p in name.split()[:2]))}
            </span>
            <span>{E(name)}</span>
          </div>
          <span class="kz-mock-pill">{E(tier)}</span>
          <span class="kz-mock-num">{comms}</span>
          <span class="kz-mock-care-cell">
            <span class="kz-mock-num">{E(care)}</span>
            <span class="kz-mock-trend {trend_class(trend)}">{E(trend)}</span>
          </span>
          <span class="kz-mock-actions">
            <span class="kz-mock-actions-total">{ai_total}</span>
            <span class="kz-mock-actions-split">
              <span class="auto">✓ {ai_auto}</span>
              <span class="pending">⏳ {ai_pending}</span>
            </span>
          </span>
        </div>''' for i, (name, tier, comms, care, trend, ai_total, ai_auto, ai_pending, active) in enumerate(rows)
    )
    return f'''<div class="kz-mock kz-mock-assistant">
      {_mock_chrome('app.kaizan.ai / dashboard / my-clients')}
      <div class="kz-mock-body">
        <div class="kz-mock-titlebar">
          <h4>My Clients</h4>
          <div class="kz-mock-tabs"><span class="is-active">My Clients</span><span>All Clients</span></div>
        </div>
        <div class="kz-mock-tablehead">
          <span>Client</span>
          <span>Tier</span>
          <span class="r">Comms</span>
          <span class="r">CARE</span>
          <span class="r">AI Actions</span>
        </div>
        <div class="kz-mock-rows">{rows_html}</div>
      </div>
    </div>'''


def scene_helpers() -> str:
    """Scene 02 - AI Helpers acting on Acme."""
    helpers = [
        ('K', 'Reply drafter',     'Drafted QBR follow-up to Sarah, adds three outcomes from yesterday\'s call.', '2 min ago'),
        ('K', 'Risk watcher',      'Mike has been quiet 21 days. Re-intro draft ready, CC\'d James.',                '14 min ago'),
        ('K', 'Expansion scout',   '"Do you do analytics?" picked up on Tue\'s call. Scoped pitch ready.',         '1 hr ago'),
        ('K', 'QBR builder',       'Friday deck compiled from 12 meetings. Awaiting your review.',                    'today'),
    ]
    cards_html = '\n'.join(
        f'''<div class="kz-mock-helper">
          <span class="kz-mock-helper-icon">{E(icon)}</span>
          <div class="kz-mock-helper-body">
            <div class="kz-mock-helper-name">{E(name)}</div>
            <div class="kz-mock-helper-text">{E(text)}</div>
          </div>
          <div class="kz-mock-helper-meta">
            <div class="kz-mock-helper-when">{E(when)}</div>
            <a class="kz-mock-helper-open">Open →</a>
          </div>
        </div>''' for icon, name, text, when in helpers
    )
    return f'''<div class="kz-mock kz-mock-helpers">
      {_mock_chrome('app.kaizan.ai / clients / acme-creative / helpers')}
      <div class="kz-mock-body">
        <div class="kz-mock-titlebar">
          <h4>Helpers · Acme Creative</h4>
          <span class="kz-mock-running"><span class="kz-mock-dot"></span> auto-running</span>
        </div>
        <div class="kz-mock-helpers-list">{cards_html}</div>
      </div>
    </div>'''


def scene_care() -> str:
    """Scene 03 - CARE radar + dimension scores."""
    dims = [
        ('C', 'Client sentiment',  '8.4', 84),
        ('A', 'Activity',          '7.2', 72),
        ('R', 'Relationship',      '6.8', 68),
        ('E', 'Expansion',         '7.9', 79),
    ]
    bars_html = '\n'.join(
        f'''<div class="kz-mock-bar">
          <span class="kz-mock-bar-letter">{E(k)}</span>
          <span class="kz-mock-bar-name">{E(name)}</span>
          <span class="kz-mock-bar-track"><span style="width:{pct}%"></span></span>
          <span class="kz-mock-bar-num">{E(score)}</span>
        </div>''' for k, name, score, pct in dims
    )
    # Simple SVG radar - 4-axis polygon. Cleaner than 6 axes; fits aesthetic.
    radar_svg = '''<svg viewBox="-110 -110 220 220" class="kz-mock-radar">
      <!-- grid rings -->
      <polygon points="0,-100 100,0 0,100 -100,0" fill="none" stroke="rgba(0,0,0,0.08)" stroke-width="1"/>
      <polygon points="0,-66 66,0 0,66 -66,0"     fill="none" stroke="rgba(0,0,0,0.08)" stroke-width="1"/>
      <polygon points="0,-33 33,0 0,33 -33,0"     fill="none" stroke="rgba(0,0,0,0.08)" stroke-width="1"/>
      <!-- spokes -->
      <line x1="0" y1="-100" x2="0" y2="100" stroke="rgba(0,0,0,0.08)"/>
      <line x1="-100" y1="0" x2="100" y2="0" stroke="rgba(0,0,0,0.08)"/>
      <!-- score polygon  C 84  A 72  R 68  E 79 -->
      <polygon points="0,-84 72,0 0,68 -79,0" fill="rgba(255,185,0,0.30)" stroke="#FFB900" stroke-width="2"/>
      <circle cx="0"   cy="-84" r="3.5" fill="#FFB900" stroke="#0A0A0A" stroke-width="1"/>
      <circle cx="72"  cy="0"   r="3.5" fill="#FFB900" stroke="#0A0A0A" stroke-width="1"/>
      <circle cx="0"   cy="68"  r="3.5" fill="#FFB900" stroke="#0A0A0A" stroke-width="1"/>
      <circle cx="-79" cy="0"   r="3.5" fill="#FFB900" stroke="#0A0A0A" stroke-width="1"/>
      <!-- axis labels -->
      <text x="0"   y="-110" text-anchor="middle" font-size="11" font-weight="700" fill="#0A0A0A">C</text>
      <text x="112" y="4"    text-anchor="start"  font-size="11" font-weight="700" fill="#0A0A0A">A</text>
      <text x="0"   y="120"  text-anchor="middle" font-size="11" font-weight="700" fill="#0A0A0A">R</text>
      <text x="-112" y="4"   text-anchor="end"    font-size="11" font-weight="700" fill="#0A0A0A">E</text>
    </svg>'''
    return f'''<div class="kz-mock kz-mock-care">
      {_mock_chrome('app.kaizan.ai / clients / acme-creative / care')}
      <div class="kz-mock-body">
        <div class="kz-mock-titlebar">
          <h4>CARE · Acme Creative</h4>
          <div class="kz-mock-score">
            <span class="num">7.6</span><span class="lbl">overall · ↑ +0.4 7d</span>
          </div>
        </div>
        <div class="kz-mock-care-grid">
          <div class="kz-mock-care-radar">{radar_svg}</div>
          <div class="kz-mock-care-bars">{bars_html}</div>
        </div>
      </div>
    </div>'''


def scene_chatbot() -> str:
    """Scene 04 - chatbot with citations."""
    user1 = "What's the renewal risk on Acme?"
    bot1_lines = [
        "Two flags worth a look this week:",
        "• Mike (procurement) hasn’t replied in 21 days - usually 3.",
        "• Sentiment dipped 0.4 after the May 6 review.",
        "Otherwise activity and expansion signals stay healthy.",
    ]
    user2 = "Draft a re-intro to Mike."
    bot2_lines = [
        "Drafted - tone matches your last 8 emails to procurement.",
        "Included the analytics add-on context from Tuesday’s call.",
    ]
    citations1 = ['Email · 21d ago', 'May 6 review', 'CARE A · 7.2']
    citations2 = ['Tue call · 14:30', 'Email pattern · 90d']
    cit1_html = ' '.join(f'<span class="kz-mock-cite">{E(c)}</span>' for c in citations1)
    cit2_html = ' '.join(f'<span class="kz-mock-cite">{E(c)}</span>' for c in citations2)
    chips = ['Recent key moments', 'Renewal risk', 'Coverage gaps', 'Expansion ideas']
    chips_html = ' '.join(f'<span class="kz-mock-chip">{E(c)}</span>' for c in chips)
    return f'''<div class="kz-mock kz-mock-chatbot">
      {_mock_chrome('app.kaizan.ai / clients / acme-creative / chatbot')}
      <div class="kz-mock-body">
        <div class="kz-mock-titlebar">
          <h4>Chatbot · Acme Creative</h4>
          <span class="kz-mock-mcp">MCP · CLAUDE</span>
        </div>
        <div class="kz-mock-chat">
          <div class="kz-mock-msg user"><div class="bubble">{E(user1)}</div></div>
          <div class="kz-mock-msg ai">
            <div class="bubble">
              {''.join(f"<p>{l}</p>" for l in bot1_lines)}
              <div class="cites">{cit1_html}</div>
            </div>
          </div>
          <div class="kz-mock-msg user"><div class="bubble">{E(user2)}</div></div>
          <div class="kz-mock-msg ai">
            <div class="bubble">
              {''.join(f"<p>{l}</p>" for l in bot2_lines)}
              <div class="cites">{cit2_html}</div>
            </div>
          </div>
        </div>
        <div class="kz-mock-input">
          <span class="placeholder">Ask about this client&hellip;</span>
          <span class="send"><svg width="11" height="11" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" style="display:inline-block;vertical-align:-1px"><path d="M3 9L9 3M4 3h5v5"/></svg></span>
        </div>
        <div class="kz-mock-chips">{chips_html}</div>
      </div>
    </div>'''


# Scene index → renderer (kept in sync with scene tab labels in render_home)
SCENES = [scene_assistant, scene_helpers, scene_care, scene_chatbot]


# ─────────────────────────────────────────────────────────────────────
# PAGE TEMPLATES
# ─────────────────────────────────────────────────────────────────────

# ── 14-day free trial form (home hero) ───────────────────────────────
# Mailchimp embedded form "Header - trial" (audience 1ea9163949). The inputs use
# the audience's merge-field names; assets/js/trial-form.js submits via JSONP so
# the visitor stays on the page, and fills the hidden UTM fields from the URL.
TRIAL_MC_F_ID = '001aefe5f0'
TRIAL_MC_POST = ('https://kaizan.us6.list-manage.com/subscribe/post'
                 f'?u=b61e5cb1cebf0c30b44ebb455&id=1ea9163949&f_id={TRIAL_MC_F_ID}')
TRIAL_MC_JSON = TRIAL_MC_POST.replace('/subscribe/post?', '/subscribe/post-json?')
TRIAL_MC_HONEYPOT = 'b_b61e5cb1cebf0c30b44ebb455_1ea9163949'
# Tag IDs Mailchimp should apply to every UK trial-form signup (audience 1ea9163949).
# /us/ overrides this to its own tag IDs - see US_TRIAL_TAGS in build_us_locale().
TRIAL_MC_TAGS = '3789537,3789536'

# Hidden attribution fields: (merge tag, URL query parameter that fills it).
TRIAL_UTM_FIELDS = [
    ('UTMSRC', 'utm_source'), ('UTMMED', 'utm_medium'), ('UTMTRM', 'utm_term'),
    ('UTMQRPLC', 'qr_placement'), ('UTMCTA', 'utm_cta'),
    ('UTMCAMP', 'utm_campaign'), ('UTMCONT', 'utm_content'),
    ('UTMCOUNTRY', 'utm_country'),
    ('UTMUSP', 'utm_usp'), ('UTMANGL', 'utm_angle'), ('UTMHOOK', 'utm_hook'),
    ('GCLID', 'gclid'), ('UTMID', 'utm_id'), ('UTMADGRP', 'utm_adgroup'),
]

# The newsletter audience (id 40f0f855d8) names two merge fields differently from the trial audience,
# and tags subscribers by id. Values from its Mailchimp embed.
NEWSLETTER_MC_FIELD_NAMES = {'UTMANGL': 'UTMANGLE', 'UTMADGRP': 'UTMADGROUP'}
NEWSLETTER_MC_TAGS = '3789803'

# Values must match the Mailchimp MMERGE12 dropdown choices exactly.
TRIAL_HEARD_OPTIONS = [
    'Google Search', 'LinkedIn', 'Social Media (Facebook/Instagram/TikTok/YouTube)',
    'AI Tool (Chat GPT/Claude/Gemini)', 'Referral (Friend/Colleague/Word of Mouth)',
    'Email Newsletter', 'Event/Conference', 'Other',
]

CHECK_SVG = ('<svg width="11" height="9" viewBox="0 0 12 10" fill="none">'
             '<path d="M1 5L4.5 8.5L11 1.5" stroke="#000" stroke-width="1.8" '
             'stroke-linecap="round" stroke-linejoin="round"/></svg>')

# Signal-map motif in the form's top-right corner (decorative).
TRIAL_SIGNAL_SVG = '''<svg class="kz-trial-art" viewBox="0 0 280 150" aria-hidden="true">
  <circle cx="140" cy="78" r="62" fill="none" stroke="currentColor" stroke-width="0.6" opacity="0.10"/>
  <circle cx="140" cy="78" r="40" fill="none" stroke="currentColor" stroke-width="0.6" opacity="0.18"/>
  <circle cx="140" cy="78" r="22" fill="none" stroke="currentColor" stroke-width="0.6" opacity="0.28"/>
  <g stroke="currentColor" stroke-linecap="round">
    <line x1="140" y1="78" x2="82" y2="38" stroke-width="0.8" opacity="0.32"/>
    <line x1="140" y1="78" x2="58" y2="92" stroke-width="1.6" opacity="0.62"/>
    <line x1="140" y1="78" x2="198" y2="30" stroke-width="1" opacity="0.42"/>
    <line x1="140" y1="78" x2="224" y2="82" stroke-width="1.6" opacity="0.58"/>
    <line x1="140" y1="78" x2="170" y2="128" stroke-width="0.9" opacity="0.36"/>
    <line x1="140" y1="78" x2="98" y2="122" stroke-width="1.1" opacity="0.46"/>
    <line x1="140" y1="78" x2="246" y2="42" stroke-width="0.6" opacity="0.22" stroke-dasharray="2 3"/>
  </g>
  <g fill="currentColor">
    <circle cx="82" cy="38" r="3.5"/><circle cx="198" cy="30" r="2.5"/><circle cx="224" cy="82" r="5"/>
    <circle cx="170" cy="128" r="2.5"/><circle cx="98" cy="122" r="4"/><circle cx="246" cy="42" r="2"/>
  </g>
  <circle cx="58" cy="92" r="6" fill="#FFB900" stroke="currentColor" stroke-width="1.5"/>
  <circle cx="58" cy="92" r="2" fill="currentColor"/>
  <circle cx="198" cy="30" r="9" fill="none" stroke="#FFB900" stroke-width="1.4" opacity="0.7"/>
  <circle cx="140" cy="78" r="9" fill="currentColor"/>
  <circle cx="140" cy="78" r="3.5" fill="#FFB900"/>
  <g fill="#FFB900">
    <circle cx="32" cy="22" r="2"/><circle cx="258" cy="118" r="2.2"/>
    <circle cx="22" cy="108" r="1.4" opacity="0.6"/><circle cx="262" cy="62" r="1.6" opacity="0.65"/>
    <circle cx="48" cy="138" r="1.4" opacity="0.55"/>
  </g>
  <path d="M 14 56 L 18 60 L 14 64 L 10 60 Z" fill="#FFB900" stroke="currentColor" stroke-width="0.8"/>
  <path d="M 268 18 L 272 22 L 268 26 L 264 22 Z" fill="#FFB900" stroke="currentColor" stroke-width="0.8"/>
</svg>'''


def trial_done_inner_html() -> str:
    """The "you're in" confirmation copy shown on the standalone /confirmation/
    page (render_confirmation) that the trial form redirects to on success."""
    return '''<div class="kz-trial-badge"><span class="dot"></span>You&rsquo;re in</div>
          <h2 class="kz-trial-title">Thanks, your free trial is on its way.</h2>
          <p class="kz-trial-sub">Check your inbox, we&rsquo;ll email you the next steps to get your
            14-day trial set up.</p>'''


FEATURE_FILM = 'blog/ai-for-client-service/future-of-client-service/#film'


def watch_video_btn(depth: int, cls: str = 'kz-hero-pill', style: str = '') -> str:
    """Hero button under "Book a demo", styled exactly like it (pass that button's classes and
    style): opens the Kaizan video on its feature post."""
    style_attr = f' style="{style}"' if style else ''
    return (f'<a class="{cls} kz-watch-btn" href="{relpath(depth)}{FEATURE_FILM}"{style_attr}>'
            '<span class="kz-watch-btn-ic" aria-hidden="true"></span>Watch the video</a>')


def trial_hero_copy_html(depth: int) -> str:
    """The hero headline/lede/checks/CTA-stack that sits beside the trial card
    on the home hero. Shared with render_confirmation() so the /confirmation/
    page matches the homepage hero exactly."""
    p = relpath(depth)
    return f'''<div class="kz-hero-copy kz-hero-copy--v2">
        <div class="kz-hero-deco" aria-hidden="true">
          <div class="kz-hero-bubble kz-hero-bubble--blue"><span></span><span></span></div>
          <div class="kz-hero-bubble kz-hero-bubble--teal"><span></span><span></span></div>
          <div class="kz-hero-bubble kz-hero-bubble--gold"><span></span><span></span></div>
          <span class="kz-hero-dot kz-hero-dot--blue"></span>
          <span class="kz-hero-dot kz-hero-dot--teal"></span>
          <span class="kz-hero-dot kz-hero-dot--gold"></span>
          <span class="kz-hero-dot kz-hero-dot--red"></span>
          <span class="kz-hero-dot kz-hero-dot--purple"></span>
          <span class="kz-hero-dot kz-hero-dot--sage"></span>
        </div>
        <div class="kz-hero-copy-inner">
          <h1 class="kz-hero-v2-h1">Turn client conversations into revenue</h1>
          <p class="kz-hero-v2-lede">Kaizan turns every call, email and signal into the next
            best action so you keep every client and grow every account.</p>
          <div class="kz-hero-v2-cta">
            <a class="kz-hero-pill" href="{p}demo/">Book a demo</a>
          </div>
        </div>
      </div>'''


def trial_form_html(depth: int) -> str:
    """The dark "Start your 14-day free trial" card. Company, job title and source
    are revealed once name, email and phone are filled in. Required fields (red
    asterisk) match the Mailchimp audience settings."""
    p = relpath(depth)
    heard = '\n'.join(f'<option value="{E(o)}">{E(o)}</option>' for o in TRIAL_HEARD_OPTIONS)
    utm = '\n'.join(f'<input type="hidden" name="{tag}" id="mce-{tag}" value="" data-utm="{param}">'
                    for tag, param in TRIAL_UTM_FIELDS)
    arrow = ('<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
             'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
             '<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>')
    return f'''<div class="kz-trial" data-trial>
        <!-- Collapse the optional fields before first paint; trial-form.js is deferred. -->
        <script>document.currentScript.parentNode.classList.add('is-js');</script>
        <form class="kz-trial-form" id="mc-embedded-subscribe-form" name="mc-embedded-subscribe-form"
              action="{E(TRIAL_MC_POST)}" data-mc-json="{E(TRIAL_MC_JSON)}" method="post" target="_blank">
          <h2 class="kz-trial-title">Start your 14-day free trial</h2>
          <p class="kz-trial-sub">Discover the risks and growth opportunities in your own client
            conversations, benchmarked against best-in-class.</p>
          <div class="kz-trial-fields">
            <div class="kz-trial-row">
              <div class="kz-trial-field">
                <label for="mce-FNAME">First name <span class="req" aria-hidden="true">*</span></label>
                <input id="mce-FNAME" name="FNAME" type="text" placeholder="Jamie" autocomplete="given-name" required>
              </div>
              <div class="kz-trial-field">
                <label for="mce-LNAME">Last name <span class="req" aria-hidden="true">*</span></label>
                <input id="mce-LNAME" name="LNAME" type="text" placeholder="Rivera" autocomplete="family-name" required>
              </div>
            </div>
            <div class="kz-trial-row">
              <div class="kz-trial-field">
                <label for="mce-EMAIL">Work email <span class="req" aria-hidden="true">*</span></label>
                <input id="mce-EMAIL" name="EMAIL" type="email" placeholder="you@company.com" autocomplete="email" required>
              </div>
              <div class="kz-trial-field">
                <label for="mce-PHONE">Phone number <span class="req" aria-hidden="true">*</span></label>
                <input id="mce-PHONE" name="PHONE" type="tel" placeholder="07700 900000" autocomplete="tel" required>
              </div>
            </div>
            <div class="kz-trial-more" data-trial-more>
              <div class="kz-trial-more-inner">
                <div class="kz-trial-row">
                  <div class="kz-trial-field">
                    <label for="mce-COMPNAME">Company name <span class="req" aria-hidden="true">*</span></label>
                    <input id="mce-COMPNAME" name="COMPNAME" type="text" placeholder="Acme &amp; Co." autocomplete="organization" required>
                  </div>
                  <div class="kz-trial-field">
                    <label for="mce-JOBT">Job title <span class="req" aria-hidden="true">*</span></label>
                    <input id="mce-JOBT" name="JOBT" type="text" placeholder="Head of Client Services" autocomplete="organization-title" required>
                  </div>
                </div>
                <div class="kz-trial-field">
                  <label for="mce-MMERGE12">How did you hear about us?</label>
                  <select id="mce-MMERGE12" name="MMERGE12">
                    <option value="">Select an option</option>
                    {heard}
                  </select>
                </div>
              </div>
            </div>
          </div>
          <!-- Attribution: filled from the page URL's UTM parameters by trial-form.js -->
          {utm}
          <!-- Tags Mailchimp applies automatically to every signup from this form -->
          <div hidden><input type="hidden" name="tags" value="{TRIAL_MC_TAGS}"></div>
          <!-- Mailchimp bot-prevention field, keep, do not remove -->
          <div style="position:absolute;left:-5000px;" aria-hidden="true">
            <input type="text" name="{TRIAL_MC_HONEYPOT}" tabindex="-1" value="">
          </div>
          <button type="submit" name="subscribe" class="kz-trial-submit">Start my free trial {arrow}</button>
          <p class="kz-trial-msg" data-trial-msg role="status" aria-live="polite"></p>
          <p class="kz-trial-legal" data-trial-legal>
            By submitting your details to Kaizan you are showing interest in our product and so we may
            contact you from time to time about our product and services. You may unsubscribe from these
            communications at any time. Please review our <a href="{p}privacy-policy/">Privacy Policy</a>
            for information on how to unsubscribe and our privacy practices.
          </p>
        </form>
      </div>'''


def playbooks_sections_html() -> str:
    """Ported 'Playbooks / risk / actions / growth' section. Site font; scroll-synced
    bubble-traveler connectors (assets/js/site.js: initPbConnectors)."""
    return '''<div class="kz-pb" id="sceneRoot">
  <!-- connector A travelers: Playbooks illustration -> One source of truth (left side) -->
  <div class="bubbleTraveler connA" style="background: #2F5FE0; z-index: 1; box-shadow: 0 10px 26px rgba(47,95,224,.4);">
    <span class="travelerLine" style="top: 10px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 18px; right: 16px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connA" style="background: #1FA591; width: 40px; height: 30px; z-index: 1; box-shadow: 0 10px 24px rgba(31,165,145,.4);">
    <span class="travelerLine" style="top: 9px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 16px; right: 14px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connA" style="background: #FFB900; width: 36px; height: 27px; z-index: 1; box-shadow: 0 10px 22px #FFB90066;">
    <span class="travelerLine" style="top: 8px; background: rgba(23,21,17,.55);"></span>
    <span class="travelerLine" style="top: 14px; right: 13px; background: rgba(23,21,17,.4);"></span>
  </div>

  <!-- connector B travelers: One source of truth (left side) -> Every action stays inside Kaizan (right side) -->
  <div class="bubbleTraveler connB" style="background: #1FA591; z-index: 1; box-shadow: 0 10px 24px rgba(31,165,145,.4);">
    <span class="travelerLine" style="top: 10px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 18px; right: 16px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connB" style="background: #7C5CFC; width: 40px; height: 30px; z-index: 1; box-shadow: 0 10px 24px rgba(124,92,252,.4);">
    <span class="travelerLine" style="top: 9px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 16px; right: 14px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connB" style="background: #E8432B; width: 36px; height: 27px; z-index: 1; box-shadow: 0 10px 22px rgba(232,67,43,.4);">
    <span class="travelerLine" style="top: 8px; background: rgba(255,255,255,.75);"></span>
    <span class="travelerLine" style="top: 14px; right: 13px; background: rgba(255,255,255,.55);"></span>
  </div>

  <!-- connector C travelers: Every action stays inside Kaizan -> One view of every client relationship -->
  <div class="bubbleTraveler connC" style="background: #2F5FE0; z-index: 1; box-shadow: 0 10px 26px rgba(47,95,224,.4);">
    <span class="travelerLine" style="top: 10px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 18px; right: 16px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connC" style="background: #E8432B; width: 40px; height: 30px; z-index: 1; box-shadow: 0 10px 24px rgba(232,67,43,.4);">
    <span class="travelerLine" style="top: 9px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 16px; right: 14px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connC" style="background: #FFB900; width: 36px; height: 27px; z-index: 1; box-shadow: 0 10px 22px #FFB90066;">
    <span class="travelerLine" style="top: 8px; background: rgba(23,21,17,.55);"></span>
    <span class="travelerLine" style="top: 14px; right: 13px; background: rgba(23,21,17,.4);"></span>
  </div>
  <!-- ================= Playbooks that run themselves ================= -->
  <section style="padding: 72px var(--kz-gutter) 96px; overflow: hidden; position: relative; z-index: 2;">
    <div style="max-width: 1240px; margin: 0 auto; display: flex; flex-wrap: wrap; align-items: center; gap: 72px;">

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; flex-direction: column; gap: 24px;">
        <h2 style="margin: 0; font-size: 40px; line-height: 1.15; font-weight: 500; color: #000000; letter-spacing: -0.01em;">The work gets done, without your team doing it</h2>
        <p style="margin: 0; font-size: 17px; line-height: 1.6; color: #4A4639; max-width: 46ch;">Kaizan's AI Helpers sit on every client account, handling the admin that used to eat your week:</p>
        <div style="display: flex; flex-direction: column; gap: 14px; margin-top: 4px;">
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Every call, email and chat captured and summarised</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Follow-ups and replies drafted for your approval</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">CRM and project tools updated automatically</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">QBRs and account briefs ready before you ask</span></div>
        </div>
        <a href="/demo/" style="display: inline-flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 16px; font-weight: 600; color: #171511; border-bottom: 2px solid #FFB900; width: fit-content; padding-bottom: 2px;">Book a demo<svg width="16" height="12" viewBox="0 0 16 12" fill="none"><path d="M1 6H15M15 6L10 1M15 6L10 11" stroke="#171511" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"></path></svg></a>
      </div>

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; justify-content: center;">
        <div id="launchZoneA" style="position: relative; width: 100%; max-width: 540px; height: 460px;">

          <!-- BOLD themed decorative: glow behind the playbook bubble cluster -->
          <div style="position: absolute; left: -40px; top: -10px; width: 300px; height: 240px; background: radial-gradient(circle, #2F5FE0 0%, transparent 70%); opacity: .2; z-index: 0;"></div>

          <div style="position: absolute; left: -10px; top: 10px; width: 170px; height: 120px; background: #2F5FE0; opacity: 0.88; border-radius: 26px 26px 6px 26px; box-shadow: 0 24px 40px rgba(47,95,224,.4); animation: cardFloat 5.5s ease-in-out infinite; z-index: 0; padding: 20px 22px;">
            <span style="display: block; height: 8px; width: 70%; border-radius: 999px; background: rgba(255,255,255,.85); margin-bottom: 12px;"></span>
            <span style="display: block; height: 8px; width: 45%; border-radius: 999px; background: rgba(255,255,255,.6);"></span>
          </div>
          <div style="position: absolute; right: 10px; bottom: -10px; width: 130px; height: 95px; background: #E8432B; opacity: 0.88; border-radius: 24px 24px 24px 6px; box-shadow: 0 20px 34px rgba(232,67,43,.38); animation: cardFloat 4.8s ease-in-out infinite; animation-delay: .5s; z-index: 0; padding: 16px 18px;">
            <span style="display: block; height: 7px; width: 65%; border-radius: 999px; background: rgba(255,255,255,.85); margin-bottom: 10px;"></span>
            <span style="display: block; height: 7px; width: 40%; border-radius: 999px; background: rgba(255,255,255,.6);"></span>
          </div>

          <div style="position: absolute; left: 0; top: 60px; width: 440px; max-width: 100%; background: #FFFFFF; border-radius: 16px; box-shadow: 0 24px 48px rgba(23,21,17,0.12); padding: 28px; z-index: 2; animation: cardFloat 5.5s ease-in-out infinite;">
            <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px;">
              <h3 style="margin: 0; font-size: 22px; font-weight: 600; color: #000000;">Renewal playbook</h3>
              <span style="font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: #66625A; background: #EDE8DA; padding: 6px 10px; border-radius: 999px;">Stage 3 of 5</span>
            </div>
            <div style="display: flex; flex-direction: column; gap: 10px;">
              <div style="display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px;">
                <span style="flex: none; width: 18px; height: 18px; border-radius: 6px; background: #FFB900; display: flex; align-items: center; justify-content: center;"><svg width="10" height="8" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span>
                <span style="font-size: 14px; color: #171511; text-decoration: line-through; opacity: .6;">Usage review sent</span>
              </div>
              <div style="display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px;">
                <span style="flex: none; width: 18px; height: 18px; border-radius: 6px; background: #FFB900; display: flex; align-items: center; justify-content: center;"><svg width="10" height="8" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span>
                <span style="font-size: 14px; color: #171511; text-decoration: line-through; opacity: .6;">Stakeholder map confirmed</span>
              </div>
              <div style="display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 1.5px solid #FFB900; border-radius: 12px; background: rgba(255,185,0,0.08);">
                <span style="flex: none; width: 18px; height: 18px; border-radius: 6px; border: 2px solid #171511;"></span>
                <span style="font-size: 14px; color: #171511; font-weight: 500;">Draft renewal proposal</span>
              </div>
              <div style="display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px; opacity: .5;">
                <span style="flex: none; width: 18px; height: 18px; border-radius: 6px; border: 2px solid #C9C4B4;"></span>
                <span style="font-size: 14px; color: #171511;">Exec sign-off</span>
              </div>
            </div>
          </div>

          <div id="bubbleOriginA" style="position: absolute; right: 36px; top: 0px; width: 1px; height: 1px;"></div>
          <div style="position: absolute; right: 0px; top: 0px; width: 150px; background: #FFFFFF; border-radius: 14px; box-shadow: 0 16px 32px rgba(23,21,17,0.14); padding: 16px 16px 20px; text-align: center; z-index: 3;">
            <div style="position: absolute; top: -14px; left: 50%; transform: translateX(-50%); width: 28px; height: 28px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 10px rgba(23,21,17,0.18);"><svg width="14" height="12" viewBox="0 0 14 12" fill="none"><path d="M1.5 6.2L5 9.7L12.5 1.5" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></div>
            <div style="font-size: 10px; letter-spacing: 0.04em; text-transform: uppercase; color: #66625A; margin: 6px 0 6px;">Owner</div>
            <div style="font-size: 14px; font-weight: 600; color: #000000; margin-bottom: 12px;">Jordan Lee</div>
            <div style="width: 56px; height: 56px; margin: 0 auto; border-radius: 999px; background: #7FB59E; color: #171511; font-size: 18px; font-weight: 700; display: flex; align-items: center; justify-content: center;">JL</div>
          </div>

        </div>
      </div>
    </div>
  </section>

  <!-- ================= One source of truth for every account ================= -->
  <section style="padding: 96px var(--kz-gutter); overflow: hidden; position: relative; z-index: 2;">
    <div style="max-width: 1240px; margin: 0 auto; display: flex; flex-wrap: wrap-reverse; align-items: center; gap: 72px;">

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; justify-content: center;">
        <div id="launchZoneB" style="position: relative; width: 100%; max-width: 540px; height: 340px;">

          <!-- BOLD themed decorative: glow behind the source-of-truth bubble cluster -->
          <div style="position: absolute; left: -40px; top: -30px; width: 280px; height: 220px; background: radial-gradient(circle, #1FA591 0%, transparent 70%); opacity: .2; z-index: 0;"></div>

          <div style="position: absolute; left: -10px; top: -40px; width: 160px; height: 115px; background: #1FA591; opacity: 0.88; border-radius: 26px 26px 26px 6px; box-shadow: 0 20px 36px rgba(31,165,145,.38); animation: bubbleFloat 5.2s ease-in-out infinite; z-index: 0; padding: 18px 20px;">
            <span style="display: block; height: 7px; width: 65%; border-radius: 999px; background: rgba(255,255,255,.88); margin-bottom: 10px;"></span>
            <span style="display: block; height: 7px; width: 42%; border-radius: 999px; background: rgba(255,255,255,.6);"></span>
          </div>
          <div style="position: absolute; left: 200px; top: -10px; width: 64px; height: 48px; background: #FFB900; opacity: 0.92; border-radius: 16px 16px 6px 16px; box-shadow: 0 16px 28px #FFB90066; animation: bubbleFloat 4.3s ease-in-out infinite; animation-delay: .4s; z-index: 0; padding: 8px 10px;">
            <span style="display: block; height: 5px; width: 70%; border-radius: 999px; background: rgba(23,21,17,.45); margin-bottom: 6px;"></span>
            <span style="display: block; height: 5px; width: 45%; border-radius: 999px; background: rgba(23,21,17,.3);"></span>
          </div>

          <div id="bubbleDestA" style="position: absolute; left: 10px; top: 10px; width: 1px; height: 1px;"></div>
          <div style="position: absolute; left: 0px; top: 10px; display: flex; align-items: center; gap: 10px; background: #FFFFFF; border-radius: 999px; padding: 10px 16px; box-shadow: 0 10px 22px rgba(23,21,17,0.1); z-index: 3;">
            <div style="display: flex; height: 10px; width: 64px; border-radius: 999px; overflow: hidden;"><span style="flex: 1; background: #171511;"></span><span style="flex: 1.3; background: #E8432B;"></span><span style="flex: 0.7; background: #EADFB8;"></span></div>
            <span style="font-size: 13px; font-weight: 500; color: #171511; white-space: nowrap;">Risk indicators</span>
          </div>

          <div id="bubbleOriginB" style="position: absolute; left: 20px; top: 90px; width: 1px; height: 1px;"></div>
          <div style="position: absolute; left: 0px; top: 80px; width: 270px; background: #FFFFFF; border-radius: 16px; box-shadow: 0 20px 40px rgba(23,21,17,0.12); padding: 24px; z-index: 2;">
            <div style="display: flex; align-items: flex-end; gap: 14px; height: 140px; margin-bottom: 16px;">
              <div style="width: 28px; height: 85%; background: #E8432B; border-radius: 6px 6px 0 0; transform-origin: bottom; animation: barGrow .9s ease-out both;"></div>
              <div style="width: 28px; height: 55%; background: #FFB900; border-radius: 6px 6px 0 0; transform-origin: bottom; animation: barGrow .9s ease-out both; animation-delay: .1s;"></div>
              <div style="width: 28px; height: 70%; background: #E8432B; border-radius: 6px 6px 0 0; transform-origin: bottom; animation: barGrow .9s ease-out both; animation-delay: .2s;"></div>
              <div style="width: 28px; height: 35%; background: #FFB900; border-radius: 6px 6px 0 0; transform-origin: bottom; animation: barGrow .9s ease-out both; animation-delay: .3s;"></div>
            </div>
            <div style="font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: #66625A; text-align: center;">Risk distribution</div>
          </div>

          <div style="position: absolute; right: 10px; top: 56px; width: 170px; background: #FFFFFF; border-radius: 16px; box-shadow: 0 20px 40px rgba(23,21,17,0.12); padding: 22px; z-index: 2; text-align: center;">
            <div style="width: 110px; height: 110px; margin: 0 auto 14px; border-radius: 999px; background: conic-gradient(#7FB59E 0% 82%, #EDE4C6 82% 100%); display: flex; align-items: center; justify-content: center;"><div style="width: 78px; height: 78px; border-radius: 999px; background: #FFFFFF; display: flex; align-items: center; justify-content: center; font-size: 22px; font-weight: 700; color: #000000;">82%</div></div>
            <div style="font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: #66625A;">Renewal confidence</div>
          </div>

        </div>
      </div>

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; flex-direction: column; gap: 24px;">
        <h2 style="margin: 0; font-size: 40px; line-height: 1.15; font-weight: 500; color: #000000; letter-spacing: -0.01em;">Spot risk before your client says a word</h2>
        <p style="margin: 0; font-size: 17px; line-height: 1.6; color: #4A4639; max-width: 46ch;">Kaizan scores every relationship and flags the warning signs early, so you can step in before a renewal is on the line:</p>
        <div style="display: flex; flex-direction: column; gap: 14px; margin-top: 4px;">
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">A best-in-class health score on every account, tracked over time</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Alerts for quiet stakeholders, dipping sentiment and single-threaded relationships</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Recommended next steps for each at-risk client</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">A clear view of revenue at risk across your whole portfolio</span></div>
        </div>
        <a href="/demo/" style="display: inline-flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 16px; font-weight: 600; color: #171511; border-bottom: 2px solid #FFB900; width: fit-content; padding-bottom: 2px;">Book a demo<svg width="16" height="12" viewBox="0 0 16 12" fill="none"><path d="M1 6H15M15 6L10 1M15 6L10 11" stroke="#171511" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"></path></svg></a>
      </div>

    </div>
  </section>

  <!-- ================= Every action stays inside Kaizan ================= -->
  <section style="padding: 96px var(--kz-gutter); position: relative; z-index: 2;">
    <div style="max-width: 1240px; margin: 0 auto; display: flex; flex-wrap: wrap; align-items: center; gap: 72px;">

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; flex-direction: column; gap: 24px;">
        <h2 style="margin: 0; font-size: 40px; line-height: 1.15; font-weight: 500; color: #000000; letter-spacing: -0.01em;">Recommendations built on 11M+ client conversations</h2>
        <p style="margin: 0; font-size: 17px; line-height: 1.6; color: #4A4639; max-width: 46ch;">Kaizan learns from 11M+ client conversations, so every suggestion is grounded in what actually works:</p>
        <div style="display: flex; flex-direction: column; gap: 14px; margin-top: 4px;">
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Forecast-based recommendations for every account</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Every client benchmarked against best-in-class teams</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Insight from every meeting, email and chat in one place</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">No spreadsheets, no guesswork, no relying on memory</span></div>
        </div>
        <a href="/demo/" style="display: inline-flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 16px; font-weight: 600; color: #171511; border-bottom: 2px solid #FFB900; width: fit-content; padding-bottom: 2px;">Book a demo<svg width="16" height="12" viewBox="0 0 16 12" fill="none"><path d="M1 6H15M15 6L10 1M15 6L10 11" stroke="#171511" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"></path></svg></a>
      </div>

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; justify-content: center;">
        <div id="launchZone" style="position: relative; width: 100%; max-width: 600px; height: 540px;">

          <!-- BOLD themed decorative: oversized chat bubbles -->
          <div style="position: absolute; right: -30px; top: -20px; width: 320px; height: 260px; background: radial-gradient(circle, #2F5FE0 0%, transparent 70%); opacity: .22; z-index: 0;"></div>

          <div id="bubbleOrigin" style="position: absolute; right: 150px; top: 40px; width: 1px; height: 1px;"></div>
          <div id="bubbleDestB" style="position: absolute; right: 190px; top: 70px; width: 1px; height: 1px;"></div>

          <div style="position: absolute; right: 120px; top: -10px; width: 190px; height: 118px; background: #2F5FE0; border-radius: 30px 30px 30px 8px; box-shadow: 0 26px 44px rgba(47,95,224,.35); animation: bigBob 4.2s ease-in-out infinite; --r: -6deg; z-index: 1; padding: 22px 26px;">
            <span style="display: block; height: 11px; border-radius: 6px; background: rgba(255,255,255,.92); width: 100%;"></span>
            <span style="display: block; height: 11px; border-radius: 6px; background: rgba(255,255,255,.72); width: 76%; margin-top: 10px;"></span>
            <span style="display: block; height: 11px; border-radius: 6px; background: rgba(255,255,255,.55); width: 54%; margin-top: 10px;"></span>
          </div>
          <!-- next to the AI Actions card (right-hand gutter), not stacked on top of it or the assigned-to card -->
          <div style="position: absolute; right: 14px; top: 240px; width: 110px; height: 128px; background: #E8432B; border-radius: 26px 26px 8px 26px; box-shadow: 0 22px 38px rgba(232,67,43,.32); animation: bigBob 4.2s ease-in-out infinite; animation-delay: .5s; --r: 7deg; z-index: 2; padding: 18px 16px;">
            <span style="display: block; height: 10px; border-radius: 6px; background: rgba(255,255,255,.92); width: 100%;"></span>
            <span style="display: block; height: 10px; border-radius: 6px; background: rgba(255,255,255,.65); width: 62%; margin-top: 9px;"></span>
          </div>

          <div style="position: absolute; right: 70px; top: 150px; width: 170px; height: 44px; background: radial-gradient(circle, #FFB900 0%, transparent 72%); opacity: .55; animation: glowPulse 2.2s ease-in-out infinite; z-index: 0;"></div>
          <div style="position: absolute; right: 95px; top: 148px; width: 120px; height: 84px; background: #FFB900; border-radius: 30px 30px 30px 8px; box-shadow: 0 22px 38px rgba(23,21,17,.22); display: flex; align-items: center; justify-content: center; gap: 8px; z-index: 2;">
            <span style="width: 12px; height: 12px; border-radius: 999px; background: #171511; animation: typeDot 1.1s infinite; animation-delay: 0s;"></span>
            <span style="width: 12px; height: 12px; border-radius: 999px; background: #171511; animation: typeDot 1.1s infinite; animation-delay: .15s;"></span>
            <span style="width: 12px; height: 12px; border-radius: 999px; background: #171511; animation: typeDot 1.1s infinite; animation-delay: .3s;"></span>
          </div>


          <div style="position: absolute; left: 10px; bottom: 10px; width: 136px; height: 92px; background: #7C5CFC; border-radius: 8px 30px 30px 30px; box-shadow: 0 20px 34px rgba(124,92,252,.3); animation: bigBob 4.2s ease-in-out infinite; animation-delay: .9s; --r: -4deg; z-index: 0; padding: 16px 20px;">
            <span style="display: block; height: 9px; border-radius: 5px; background: rgba(255,255,255,.9); width: 100%;"></span>
            <span style="display: block; height: 9px; border-radius: 5px; background: rgba(255,255,255,.6); width: 58%; margin-top: 8px;"></span>
          </div>

          <div style="position: absolute; left: 0; top: 130px; width: 460px; max-width: 100%; background: #FFFFFF; border-radius: 16px; box-shadow: 0 24px 48px rgba(23,21,17,0.12); padding: 28px; z-index: 3;">
            <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px;">
              <h3 style="margin: 0; font-size: 24px; font-weight: 600; color: #000000;">AI Actions</h3>
              <button style="border: none; background: #FFB900; color: #171511; font-size: 14px; font-weight: 600; padding: 10px 16px; border-radius: 999px; display: flex; align-items: center; gap: 6px; cursor: default;"><svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M6 1V11M1 6H11" stroke="#171511" stroke-width="1.8" stroke-linecap="round"></path></svg>New action</button>
            </div>
            <div style="display: flex; flex-direction: column; gap: 12px;">
              <div style="display: flex; align-items: center; gap: 12px; padding: 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px;"><svg width="12" height="16" viewBox="0 0 12 16" fill="none" style="flex: none;"><circle cx="2" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="14" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="14" r="1.4" fill="#C9C4B4"></circle></svg><div style="flex: 1; min-width: 0;"><div style="font-size: 14px; font-weight: 500; color: #171511; margin-bottom: 6px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">Draft renewal proposal - Acme Creative</div><div style="height: 6px; border-radius: 999px; background: #EDE8DA; overflow: hidden;"><div style="width: 70%; height: 100%; background: #FFB900;"></div></div></div><div style="flex: none; width: 28px; height: 28px; border-radius: 999px; background: #D8A678; color: #171511; font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center;">AC</div></div>
              <div style="display: flex; align-items: center; gap: 12px; padding: 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px;"><svg width="12" height="16" viewBox="0 0 12 16" fill="none" style="flex: none;"><circle cx="2" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="14" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="14" r="1.4" fill="#C9C4B4"></circle></svg><div style="flex: 1; min-width: 0;"><div style="font-size: 14px; font-weight: 500; color: #171511; margin-bottom: 6px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">Escalate CARE risk - Northwind</div><div style="height: 6px; border-radius: 999px; background: #EDE8DA; overflow: hidden;"><div style="width: 30%; height: 100%; background: #E8432B;"></div></div></div><div style="flex: none; width: 28px; height: 28px; border-radius: 999px; background: #2F5FE0; color: #FFFBF0; font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center;">N</div></div>
              <div style="display: flex; align-items: center; gap: 12px; padding: 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px;"><svg width="12" height="16" viewBox="0 0 12 16" fill="none" style="flex: none;"><circle cx="2" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="14" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="14" r="1.4" fill="#C9C4B4"></circle></svg><div style="flex: 1; min-width: 0;"><div style="font-size: 14px; font-weight: 500; color: #171511; margin-bottom: 6px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">Prep QBR deck - Stark Industries</div><div style="height: 6px; border-radius: 999px; background: #EDE8DA; overflow: hidden;"><div style="width: 45%; height: 100%; background: #FFB900;"></div></div></div><div style="flex: none; width: 28px; height: 28px; border-radius: 999px; background: #7FB59E; color: #171511; font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center;">SI</div></div>
            </div>
          </div>

          <div style="position: absolute; right: 12px; top: 60px; width: 148px; background: #FFFFFF; border-radius: 14px; box-shadow: 0 16px 32px rgba(23,21,17,0.14); padding: 16px 16px 20px; text-align: center; z-index: 4;">
            <div style="position: absolute; top: -14px; left: 50%; transform: translateX(-50%); width: 28px; height: 28px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 10px rgba(23,21,17,0.18);"><svg width="14" height="12" viewBox="0 0 14 12" fill="none"><path d="M1.5 6.2L5 9.7L12.5 1.5" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></div>
            <div style="font-size: 10px; letter-spacing: 0.04em; text-transform: uppercase; color: #66625A; margin: 6px 0 6px;">Assigned to</div>
            <div style="font-size: 14px; font-weight: 600; color: #000000; margin-bottom: 12px;">Priya Shah</div>
            <div style="width: 56px; height: 56px; margin: 0 auto; border-radius: 999px; background: #FFB900; color: #171511; font-size: 18px; font-weight: 700; display: flex; align-items: center; justify-content: center;">PS</div>
          </div>

        </div>
      </div>
    </div>
  </section>

  <!-- ================= One view of every client relationship ================= -->
  <section style="padding: 96px var(--kz-gutter); position: relative; z-index: 2;">
    <div style="max-width: 1240px; margin: 0 auto; display: flex; flex-wrap: wrap-reverse; align-items: center; gap: 72px;">

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; justify-content: center;">
        <div id="revealZone" style="position: relative; width: 100%; max-width: 600px; height: 604px;">

          <div id="bubbleDest" style="position: absolute; left: 110px; top: 60px; width: 1px; height: 1px;"></div>

          <!-- BOLD themed decorative: arrival burst, confetti bubbles -->
          <div style="position: absolute; left: -30px; top: -10px; width: 300px; height: 240px; background: radial-gradient(circle, #E8432B 0%, transparent 70%); opacity: .18; z-index: 0;"></div>

          <div style="position: absolute; left: 10px; top: 0px; width: 210px; height: 128px; background: #2F5FE0; border-radius: 30px 30px 30px 8px; box-shadow: 0 26px 44px rgba(47,95,224,.35); z-index: 2; display: flex; align-items: center; justify-content: center;">
            <svg width="54" height="40" viewBox="0 0 54 40" fill="none"><path d="M2 20L14 31L26 10" stroke="#FFFFFF" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"></path><path d="M22 20L34 31L52 4" stroke="#FFFFFF" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"></path></svg>
          </div>

          <span style="animation: confetti1 1.8s ease-out infinite; animation-delay: .3s; position: absolute; left: 230px; top: 50px; width: 20px; height: 20px; border-radius: 999px; background: #E8432B; z-index: 2;"></span>
          <span style="animation: confetti2 1.8s ease-out infinite; animation-delay: .6s; position: absolute; left: 240px; top: 100px; width: 16px; height: 16px; border-radius: 999px; background: #FFB900; z-index: 2;"></span>
          <span style="animation: confetti3 1.8s ease-out infinite; animation-delay: .9s; position: absolute; left: 150px; top: 110px; width: 14px; height: 14px; border-radius: 999px; background: #2F5FE0; z-index: 2;"></span>

          <div style="position: absolute; left: 330px; top: 60px; width: 92px; height: 58px; background: #1FA591; border-radius: 22px 22px 22px 6px; box-shadow: 0 14px 24px rgba(31,165,145,.3); display: flex; flex-direction: column; justify-content: center; gap: 6px; padding: 0 14px; z-index: 1;">
            <span style="display: block; height: 7px; border-radius: 4px; background: rgba(255,255,255,.9); width: 100%;"></span>
            <span style="display: block; height: 7px; border-radius: 4px; background: rgba(255,255,255,.6); width: 60%;"></span>
          </div>

          <div style="position: absolute; left: 16px; top: 140px; display: flex; align-items: center; gap: 10px; background: #FFFFFF; border-radius: 999px; padding: 10px 16px; box-shadow: 0 10px 22px rgba(23,21,17,0.1); z-index: 3;">
            <svg width="18" height="14" viewBox="0 0 18 14" fill="none"><path d="M1 7L4.5 10.5L9 3" stroke="#2F5FE0" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path><path d="M8 7L11.5 10.5L16 3" stroke="#2F5FE0" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg>
            <span style="font-size: 13px; font-weight: 500; color: #171511; white-space: nowrap;">Signal received</span>
          </div>

          <div style="position: absolute; left: 10px; top: 184px; width: 270px; background: #FFFFFF; border-radius: 16px; box-shadow: 0 20px 40px rgba(23,21,17,0.12); padding: 24px; z-index: 2;">
            <div style="display: flex; align-items: flex-end; gap: 14px; height: 150px; margin-bottom: 16px;">
              <div style="width: 28px; height: 70%; background: #171511; border-radius: 6px 6px 0 0;"></div>
              <div style="width: 28px; height: 100%; background: #FFB900; border-radius: 6px 6px 0 0;"></div>
              <div style="width: 28px; height: 55%; background: #171511; border-radius: 6px 6px 0 0;"></div>
              <div style="width: 28px; height: 40%; background: #FFB900; border-radius: 6px 6px 0 0;"></div>
            </div>
            <div style="font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: #66625A; text-align: center;">CARE score by client</div>
          </div>

          <div style="position: absolute; right: -10px; top: 164px; width: 170px; background: #FFFFFF; border-radius: 16px; box-shadow: 0 20px 40px rgba(23,21,17,0.12); padding: 22px; z-index: 2; text-align: center;">
            <div style="width: 110px; height: 110px; margin: 0 auto 14px; border-radius: 999px; background: conic-gradient(#2F5FE0 0% 64%, #EDE4C6 64% 100%); display: flex; align-items: center; justify-content: center;"><div style="width: 78px; height: 78px; border-radius: 999px; background: #FFFFFF; display: flex; align-items: center; justify-content: center; font-size: 22px; font-weight: 700; color: #000000;">64%</div></div>
            <div style="font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: #66625A;">Expansion rate</div>
          </div>

          <div style="position: absolute; left: 10px; top: 394px; width: 430px; max-width: 100%; background: #FFFFFF; border-radius: 16px; box-shadow: 0 20px 40px rgba(23,21,17,0.12); padding: 26px 26px 20px; z-index: 2;">
            <div style="position: relative; height: 24px; margin-bottom: 10px;">
              <div style="position: absolute; left: 0; right: 0; top: 11px; height: 2px; background: #EADFB8;"></div>
              <div style="position: absolute; left: 50%; top: 2px; width: 2px; height: 20px; background: #171511; opacity: 0.4;"></div>
              <span style="position: absolute; left: 4%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
              <span style="position: absolute; left: 12%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 18%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 30%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
              <span style="position: absolute; left: 36%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 47%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
              <span style="position: absolute; left: 50%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
              <span style="position: absolute; left: 53%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 64%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 70%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
              <span style="position: absolute; left: 80%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 95%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
            </div>
            <div style="display: flex; justify-content: space-between; font-size: 12px; color: #171511;"><div><div style="font-weight: 600;">0</div><div style="color: #66625A; font-size: 11px;">Minimum</div></div><div style="text-align: center;"><div style="font-weight: 600;">6.8</div><div style="color: #66625A; font-size: 11px;">Peer average</div></div><div style="text-align: right;"><div style="font-weight: 600;">10</div><div style="color: #66625A; font-size: 11px;">Maximum</div></div></div>
          </div>

        </div>
      </div>

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; flex-direction: column; gap: 24px;">
        <h2 style="margin: 0; font-size: 40px; line-height: 1.15; font-weight: 500; color: #000000; letter-spacing: -0.01em;">Turn existing clients into your best growth channel</h2>
        <p style="margin: 0; font-size: 17px; line-height: 1.6; color: #4A4639; max-width: 46ch;">Your clients are already telling you what they want next. Kaizan makes sure you hear it:</p>
        <div style="display: flex; flex-direction: column; gap: 14px; margin-top: 4px;">
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Upsell and cross-sell opportunities flagged the moment they're raised</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Scoped pitches and proposals drafted for you</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Warm re-introductions to dormant contacts</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Expansion tracked against each client's goals</span></div>
        </div>
        <a href="/demo/" style="display: inline-flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 16px; font-weight: 600; color: #171511; border-bottom: 2px solid #FFB900; width: fit-content; padding-bottom: 2px;">Book a demo<svg width="16" height="12" viewBox="0 0 16 12" fill="none"><path d="M1 6H15M15 6L10 1M15 6L10 11" stroke="#171511" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"></path></svg></a>
      </div>
    </div>
  </section>
    </div>'''


def stats_band_html() -> str:
    """Ported black stats band (6 metrics) - no icons/'avg.', bold yellow
    numbers, original-weight title. Inherits the site font."""
    return '''<div class="kz-statsband" style="width: 100%; background: #000000; color: #FFFFFF; position: relative; overflow: hidden;">
  <section style="padding: 60px var(--kz-gutter); position: relative; z-index: 1;">
    <div style="max-width: 1300px; margin: 0 auto; text-align: center;">
      <h2 style="margin: 0 0 56px; font-size: 32px; font-weight: 500; letter-spacing: -0.01em; color: #FFFFFF;">Client teams using Kaizan see significant, measurable results:</h2>

      <div class="kz-statsband-grid" style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 44px 40px;">

        <div>
          <div>
            <div style="display: flex; align-items: baseline; justify-content: center; gap: 6px;"><div style="font-size: 62px; font-weight: 800; color: #FFB900;">26%+</div></div>
            <div style="font-size: 18px; color: #ffffff; margin-top: 8px">Average revenue increase per client</div>
          </div>
        </div>

        <div>
          <div>
            <div style="display: flex; align-items: baseline; justify-content: center; gap: 6px;"><div style="font-size: 62px; font-weight: 800; color: #FFB900;">5.4 hrs</div></div>
            <div style="font-size: 18px; color: #ffffff; margin-top: 8px">Admin saved per person, every week</div>
          </div>
        </div>

        <div>
          <div>
            <div style="display: flex; align-items: baseline; justify-content: center; gap: 6px;"><div style="font-size: 62px; font-weight: 800; color: #FFB900;">45%</div></div>
            <div style="font-size: 18px; color: #ffffff; margin-top: 8px">Of revenue at risk protected through early signals</div>
          </div>
        </div>

        <div>
          <div>
            <div style="display: flex; align-items: baseline; justify-content: center; gap: 6px;"><div style="font-size: 62px; font-weight: 800; color: #FFB900;">8%</div></div>
            <div style="font-size: 18px; color: #ffffff; margin-top: 8px">Increase in the addressable upsell pool for existing clients</div>
          </div>
        </div>

        <div>
          <div>
            <div style="display: flex; align-items: baseline; justify-content: center; gap: 6px;"><div style="font-size: 62px; font-weight: 800; color: #FFB900;">33%</div></div>
            <div style="font-size: 18px; color: #ffffff; margin-top: 8px">Lower cost to serve each client</div>
          </div>
        </div>

        <div>
          <div>
            <div style="font-size: 62px; font-weight: 800; color: #FFB900;">11M+</div>
            <div style="font-size: 18px; color: #ffffff; margin-top: 8px">Client conversations behind every recommendation</div>
          </div>
        </div>

      </div>
    </div>
  </section>
</div>'''


def render_home() -> str:
    scenes = [
        ('AI Assistant for the team',
         'Joins every call, understands every email, updates your systems. A unified system of intelligence housing what you need to know about every client relationship.'),
        ('AI Helpers on every client',
         "Specialist agents on every account, working 24/7: drafting replies, prepping QBRs, watching for risk, surfacing expansion the moment it lands."),
        ('CARE Model · Relationship health',
         "The four-pillar framework: Client satisfaction, Activity with stakeholders, Relationship strength, Expansion opportunities, scored and tracked on every account."),
        ('Chatbot and MCP',
         "Ask anything in natural language. Connect Kaizan to Claude, ChatGPT or any MCP-aware tool, answers with citations from the source conversations."),
    ]
    tour_tabs = '\n'.join(
        f'<button class="kz-tour-tab{" is-active" if i == 0 else ""}" data-tour-tab type="button">'
        f'<div class="scene">SCENE 0{i+1}</div>'
        f'<div class="title">{E(t)}</div>'
        f'<div class="desc">{E(d)}</div>'
        f'</button>'
        for i, (t, d) in enumerate(scenes)
    )

    care = [
        ('C', 'Client satisfaction',
         "Sentiment on every stakeholder and thread. Not RAG guesses: evidence pulled from the source conversations."),
        ('A', 'Activity with stakeholders',
         'Every meeting, email and call summarised against the people who matter; CRM kept honest automatically for agencies and consultancies.'),
        ('R', 'Relationship strength',
         'Coverage gaps, dormant contacts, single-threaded risk and warm re-intros, handled before you ask.'),
        ('E', 'Expansion opportunities',
         'Upsell and cross-sell signals surfaced the moment a client raises them, not next quarter.'),
    ]
    care_html = '\n'.join(
        f'<div class="kz-care-cell"><div class="glyph">{E(k)}</div>'
        f'<div class="title">{E(t)}</div><div class="desc">{E(d)}</div></div>'
        for k, t, d in care
    )

    persona_pills = '\n'.join(
        f'<a class="kz-persona-pill kz-shadow-card" href="for/{slug}/">'
        f'<span>{E(label)}</span><span class="arr">→</span></a>'
        for slug, label in PERSONA_LIST
    )

    # Carousel quotes: lead with the US case studies (Gravity Global, SearchLab,
    # NP Digital) for the US market push, then the strongest case-study quote
    # from each remaining persona page (same people/photos as the persona heroes).
    carousel_quotes = [
        dict(q='Kaizan is helping us reduce the manual tasks, the ones that take a '
               'long time but are less valuable, so we can focus on our clients.',
             name='Ada Cavalmoretti', role='Group Account Director', co='Gravity Global',
             blog='client-health/gravity-global-spotting-client-drift'),
        dict(q='This tool is an absolute game-changer. Don’t even question it. '
               'It’s money very well spent. An invaluable customer tool.',
             name='Greg Gifford', role='Chief Operating Officer', co='SearchLab',
             blog='agency-profitability/lean-mean-client-obsessed-agencies'),
        dict(q='We’ve had numerous occasions where we’ve been able to spot and '
               'identify high-risk clients that potentially were going to leave.',
             name='Brandon Smith', role='Managing Director', co='NP Digital',
             blog='client-health/np-digital-ai-client-retention'),
    ]
    # Blog post each persona is featured in - powers the card's "Read more" link.
    _persona_blog = {
        'Derek Grant': 'agency-profitability/tradedoubler-20-percent-efficiency-gain',
        'Fiona Skilton': 'client-health/from-reactive-to-proactive-client-teams',
        'Corin Ward': 'ai-for-client-service/tradedoubler-quantifying-client-conversations',
        'Hannah Carthy': 'qa/cs-leader-qa-hannah-carthy-verkeer',
        'Adam Hopkinson': 'agency-profitability/pashn-protect-revenue-save-time',
        'Gabriella Krite': 'client-software/kite-factory-unify-client-data',
        'Alex Beddoe': 'ai-for-client-service/agency-leaders-act-on-ai-now',
    }
    _by_quote_name = {pp['quote_name']: pp for pp in PERSONAS.values()}
    for _n in ['Derek Grant', 'Fiona Skilton', 'Corin Ward', 'Hannah Carthy',
               'Adam Hopkinson', 'Gabriella Krite', 'Alex Beddoe']:
        _pp = _by_quote_name[_n]
        carousel_quotes.append(dict(q=_pp['quote_pull'], name=_n,
                                    role=_pp['quote_role'], co=_pp['quote_co'],
                                    blog=_persona_blog.get(_n)))
    # Company logo per quote - shown on the card for credibility.
    company_logo = {
        'Gravity Global': 'gravity-global.svg', 'SearchLab': 'searchlab.png',
        'NP Digital': 'np-digital.png', 'Tradedoubler': 'tradedoubler.png',
        'Collective Content': 'collective-content.svg', 'Verkeer': 'verkeer.png',
        'PASHN': 'pashn-media-agency.svg', 'The Kite Factory': 'the-kite-factory.png',
        'Transmission': 'transmission.png',
    }

    # Per-company logo height (px) so every mark reads at a proportionate size.
    logo_h = {
        'Gravity Global': 52, 'SearchLab': 44, 'NP Digital': 52, 'Tradedoubler': 42,
        'Collective Content': 46, 'Verkeer': 52, 'PASHN': 35,
        'The Kite Factory': 84, 'Transmission': 42,
    }

    def _qcard(cq):
        _anon = None   # 'What our clients say' shows real names, photos and logos
        logo = '' if _anon else company_logo.get(cq['co'], '')
        h = logo_h.get(cq['co'], 52)
        inner = (f'<img class="kz-qcard-logo" '
                 f'src="assets/img/clients/{logo}" alt="{E(cq["co"])}">') if logo \
            else f'<span class="kz-qcard-co">{E(cq["co"])}</span>'
        logo_html = '' if _anon else f'<span class="kz-qcard-logobox">{inner}</span>'
        more = (f'<a class="kz-qcard-more" href="blog/{cq["blog"]}/" '
                f'aria-label="Read more: {"customer" if _anon else E(cq["co"])} story">Read more →</a>'
                if cq.get('blog') else '')
        return (f'<figure class="kz-qcard">'
                f'{logo_html}'
                f'<div class="kz-qcard-body"><q>{E(cq["q"])}</q></div>'
                f'<figcaption>{portrait(cq["name"], cq["role"], depth=0, named=True)}</figcaption>'
                f'{more}'
                f'</figure>')

    carousel_cards = '\n'.join(_qcard(cq) for cq in carousel_quotes)
    carousel_dots = '\n'.join(
        f'<button class="kz-carousel-dot" type="button" aria-label="Show quote {i + 1}"></button>'
        for i in range(len(carousel_quotes))
    )

    # Headline outcome stats - bold cards above the quote carousel.
    home_stats = [
        ('33%',  'Efficiency', 'Reduce the cost-to-serve each client'),
        ('2×',   'Capability', 'Create unique products, services & insights'),
        ('26%+', 'Revenue',    'Proactive personalised actions for each client'),
    ]
    stats_cards = '\n'.join(
        f'<div class="kz-statcard">'
        f'<div class="kz-statcard-num">{E(num)}</div>'
        f'<div class="kz-statcard-cat">{E(cat)}</div>'
        f'<div class="kz-statcard-desc">{E(desc)}</div>'
        f'</div>'
        for num, cat, desc in home_stats)

    body = f'''
    {nav_html(0, active='Home')}

    <!-- HERO -->
    <section class="kz-hero kz-hero--trial">
      {trial_hero_copy_html(0)}
      <div class="kz-trial-col">
        <span class="kz-trial-bubble" aria-hidden="true"><span></span><span></span></span>
        {trial_form_html(0)}
      </div>
    </section>

    {marquee_html(CLIENT_LOGOS, depth=0)}

    <!-- HERO REEL -->
    <section class="kz-reel-section">
      <div class="kz-reel">
        <video class="kz-reel-video" muted loop playsinline preload="none"
               poster="assets/video/hero-intro-poster.jpg{asset_v('assets/video/hero-intro-poster.jpg')}"
               data-play-inview aria-label="Kaizan product overview">
          <source src="assets/video/hero-intro.mp4{asset_v('assets/video/hero-intro.mp4')}" type="video/mp4">
        </video>
      </div>
    </section>

    <!-- WHY KAIZAN -->
    <section class="kz-why">
      <div class="kz-why-inner">
        <h2 class="kz-why-title">Why choose Kaizan&rsquo;s client intelligence?</h2>
        <div class="kz-why-grid">
          <div class="kz-why-card">
            <div class="kz-why-icon kz-why-icon--gold">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="3" stroke="#171511" stroke-width="2"></circle><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1" stroke="#171511" stroke-width="2" stroke-linecap="round"></path></svg>
            </div>
            <h3 class="kz-why-card-title">Keep the clients you&rsquo;ve won</h3>
            <p class="kz-why-card-desc">Early warning signals flag at-risk accounts while there&rsquo;s still time to act.</p>
          </div>
          <div class="kz-why-card">
            <div class="kz-why-icon kz-why-icon--blue">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="9" stroke="#FFFFFF" stroke-width="2"></circle><path d="M12 7v5l4 2" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"></path></svg>
            </div>
            <h3 class="kz-why-card-title">Get hours back every week</h3>
            <p class="kz-why-card-desc">AI Helpers draft the follow-ups, update your systems and prep the QBRs for you.</p>
          </div>
          <div class="kz-why-card">
            <div class="kz-why-icon kz-why-icon--teal">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="2" y="6" width="20" height="12" rx="2" stroke="#FFFFFF" stroke-width="2"></rect><circle cx="12" cy="12" r="3" stroke="#FFFFFF" stroke-width="2"></circle><path d="M6 9.5v5M18 9.5v5" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round"></path></svg>
            </div>
            <h3 class="kz-why-card-title">Unlock revenue hidden in your accounts</h3>
            <p class="kz-why-card-desc">Upsell and cross-sell signals surface the moment a client mentions them.</p>
          </div>
          <div class="kz-why-card">
            <div class="kz-why-icon kz-why-icon--red">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M9.5 3.5c-1.7 0-3 1.3-3 3 0 .3 0 .6.1.9A3 3 0 005 12.5c0 1.2.7 2.2 1.7 2.7-.1.3-.2.6-.2 1 0 1.7 1.3 3 3 3 .5 0 1-.1 1.4-.4" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path><path d="M14.5 3.5c1.7 0 3 1.3 3 3 0 .3 0 .6-.1.9A3 3 0 0119 12.5c0 1.2-.7 2.2-1.7 2.7.1.3.2.6.2 1 0 1.7-1.3 3-3 3-.5 0-1-.1-1.4-.4" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path><path d="M11 4v15M13 4v15" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round"></path></svg>
            </div>
            <h3 class="kz-why-card-title">11M+ client conversations</h3>
            <p class="kz-why-card-desc">Actions suggested are based on 11M+ client conversations.</p>
          </div>
        </div>
      </div>
    </section>

    <!-- PLAYBOOKS / RISK / ACTIONS / GROWTH (replaces product tour) -->
    {playbooks_sections_html()}

    <!-- CARE -->
    <section class="kz-section">
      <div class="kz-eyebrow">The CARE framework · the source of truth for your client relationships</div>
      <h2 class="kz-h2" style="margin-top:12px;max-width:880px;">
        AI Helpers working 24/7 to grow every client relationship.
      </h2>
      <div class="kz-care">{care_html}</div>
    </section>

    <!-- PERSONAS -->
    <section class="kz-personas">
      <h2 class="kz-h2" style="margin-bottom:8px;">I am a…</h2>
      <p class="kz-lede" style="margin-bottom:28px;max-width:640px;font-size:16px;">
        Pick your role to see how Kaizan fits into your week - personalised guidance, real use cases and daily workflows.
      </p>
      <div class="kz-personas-grid">{persona_pills}</div>
    </section>

    <!-- IMPACT STATS (ported black band) -->
    {stats_band_html()}

    <!-- PROOF -->
    <!-- QUOTE CAROUSEL -->
    <section class="kz-quotes">
      <div class="kz-quotes-head">
        <div class="kz-eyebrow">In their words</div>
        <h2 class="kz-quotes-title">What our clients say</h2>
      </div>
      <div class="kz-carousel" data-carousel>
        <button class="kz-carousel-arrow is-prev" type="button" data-carousel-prev aria-label="Previous quote">&lsaquo;</button>
        <div class="kz-carousel-viewport" data-carousel-viewport>
          {carousel_cards}
        </div>
        <button class="kz-carousel-arrow is-next" type="button" data-carousel-next aria-label="Next quote">&rsaquo;</button>
      </div>
      <div class="kz-carousel-dots" data-carousel-dots>{carousel_dots}</div>
    </section>

    <!-- CTA -->
    <section class="kz-cta-band">
      <h2 class="head">See your clients, clearly.</h2>
      <div class="actions">
        <a class="kz-btn kz-btn-black" style="padding:14px 24px;font-size:15px;" href="/demo/">Book a demo</a>
      </div>
    </section>

    {footer_html(0)}
    '''
    _home_desc = ('Kaizan is client success software that unifies client meetings, emails and chats to score '
                  'client health, flag risk early and surface expansion opportunities.')
    extra_head = (f'<script defer src="assets/js/trial-form.js'
                  f'{asset_v("assets/js/trial-form.js")}"></script>') + ld_script([
        ld_webpage('Kaizan: Grow Your Existing Clients, Spot Risks Before They Leave', _home_desc),
        ld_software('client success software that unifies client '
                    'meetings, emails and chats, integrates with CRMs and other business systems, and '
                    'provides real-time client health scoring and insights to recommend next steps.'),
    ], ident='home')
    return page_head('Grow Existing Clients, Spot Risks Early', 0, _home_desc,
                     extra_head=extra_head) + body + page_foot()


def _cs_stats_band_html() -> str:
    """Updated stats band (icon + 'avg.' label + white numbers) from the
    design artifact's Section5-Stats - replaces stats_band_html()'s plain
    bold-yellow-number version for this page only."""
    stats = [
        ('<rect x="4" y="3" width="14" height="18" rx="2" stroke="#FFB900" stroke-width="1.8"/>'
         '<path d="M8 8h6M8 12h6M8 16h3" stroke="#FFB900" stroke-width="1.8" stroke-linecap="round"/>'
         '<path d="M17 15l3 3-3 3" stroke="#FFB900" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
         'avg.', '26%+', 'Average revenue increase per client'),
        ('<circle cx="12" cy="12" r="9" stroke="#FFB900" stroke-width="1.8"/>'
         '<path d="M12 7v5l4 2" stroke="#FFB900" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
         'avg.', '5.4 hrs', 'Admin saved per person, every week'),
        ('<circle cx="12" cy="12" r="9" stroke="#FFB900" stroke-width="1.8"/>'
         '<circle cx="12" cy="12" r="5" stroke="#FFB900" stroke-width="1.8"/>'
         '<circle cx="12" cy="12" r="1.4" fill="#FFB900"/>',
         'avg.', '45%', 'Of revenue at risk protected through early signals'),
        ('<path d="M4 15a8 8 0 0116 0" stroke="#FFB900" stroke-width="1.8"/>'
         '<path d="M4 15h16v3a2 2 0 01-2 2H6a2 2 0 01-2-2v-3z" stroke="#FFB900" stroke-width="1.8" stroke-linejoin="round"/>',
         'avg.', '8%', 'Increase in the addressable upsell pool for existing clients'),
        ('<path d="M13 2L3 14h7l-1 8 10-12h-7l1-8z" stroke="#FFB900" stroke-width="1.6" stroke-linejoin="round"/>',
         'avg.', '33%', 'Lower cost to serve each client'),
        ('<path d="M8 21h8M12 17v4M6 4h12v3a6 6 0 01-12 0V4z" stroke="#FFB900" stroke-width="1.8" stroke-linejoin="round"/>'
         '<path d="M6 6H3a3 3 0 003 3M18 6h3a3 3 0 01-3 3" stroke="#FFB900" stroke-width="1.8" stroke-linecap="round"/>',
         None, '11M+', 'Client conversations behind every recommendation'),
    ]

    def _stat(icon, avg_label, num, desc):
        avg_html = (f'<span style="font-size:14px;font-weight:600;color:rgba(255,255,255,.55);">{E(avg_label)}</span>'
                    if avg_label else '')
        return (f'<div><svg width="30" height="30" viewBox="0 0 24 24" fill="none" '
                f'style="margin:0 auto 14px;">{icon}</svg>'
                f'<div style="display:flex;align-items:baseline;justify-content:center;gap:6px;">'
                f'{avg_html}<div style="font-size:46px;font-weight:700;color:#FFFFFF;">{E(num)}</div></div>'
                f'<div style="font-size:17px;color:#ffffff;margin-top:6px;">{E(desc)}</div></div>')

    grid = '\n'.join(_stat(*s) for s in stats)
    return f'''<div class="kz-statsband" style="width: 100%; background: #000000; color: #FFFFFF; position: relative; overflow: hidden;">
  <section style="padding: 96px var(--kz-gutter); position: relative; z-index: 1;">
    <div style="max-width: 1100px; margin: 0 auto; text-align: center;">
      <h2 style="margin: 0 0 56px; font-size: 32px; font-weight: 500; letter-spacing: -0.01em; color: #FFFFFF;">Client teams using Kaizan see significant, measurable results:</h2>
      <div class="kz-statsband-grid" style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 48px 32px;">{grid}</div>
    </div>
  </section>
</div>'''


def _cs_lets_talk_html() -> str:
    """'Let's talk' closer - 3 benefit cards + a Book a demo CTA."""
    cards = [
        ('var(--kz-yellow)', '#171511', 'Protects the revenue you already have'),
        ('#7FB59E', '#171511', 'Gives your team their week back'),
        ('#2F5FE0', '#FFFFFF', 'Unlocks growth inside existing accounts'),
    ]
    cards_html = '\n'.join(
        f'<div class="cs-lt-card" style="background:{bg};color:{fg}">{E(text)}</div>'
        for bg, fg, text in cards
    )
    arrow = ('<svg width="16" height="12" viewBox="0 0 16 12" fill="none" aria-hidden="true">'
             '<path d="M1 6H15M15 6L10 1M15 6L10 11" stroke="currentColor" stroke-width="1.6" '
             'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return f'''<section class="cs-lets-talk">
      <div class="cs-lt-inner">
        <h2 class="cs-lt-title">Let&rsquo;s talk</h2>
        <p class="cs-lt-sub">3 ways Kaizan helps your client-facing team</p>
        <div class="cs-lt-grid">{cards_html}</div>
        <a class="kz-btn kz-btn-black cs-lt-cta" href="/demo/">Book a demo {arrow}</a>
      </div>
    </section>'''


def _cs_modules_html() -> str:
    """'Explore everything Kaizan does' module carousel. Reuses the site's
    existing generic carousel engine (initQuoteCarousel in site.js runs
    against any [data-carousel] root), so prev/next/dots/drag/auto-advance
    all work with no extra JS."""
    modules = [
        ('AI Assistant', 'Joins every call and keeps your systems up to date', '''
          <div style="width:100%;height:150px;background:#171511;border-radius:12px;box-shadow:0 16px 32px rgba(23,21,17,.1);padding:14px;display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:8px;">
            <div style="background:#2A2620;border-radius:8px;display:flex;align-items:center;justify-content:center;"><div style="width:30px;height:30px;border-radius:999px;background:#D8D2BE;color:#171511;font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center;">JL</div></div>
            <div style="background:#2A2620;border-radius:8px;display:flex;align-items:center;justify-content:center;"><div style="width:30px;height:30px;border-radius:999px;background:#2F5FE0;color:#FFFFFF;font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center;">AC</div></div>
            <div style="background:#2A2620;border-radius:8px;display:flex;align-items:center;justify-content:center;"><div style="width:30px;height:30px;border-radius:999px;background:#7FB59E;color:#171511;font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center;">N</div></div>
            <div style="background:var(--kz-yellow);border-radius:8px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;box-shadow:0 0 0 2px #FFFFFF inset;">
              <img src="/assets/img/kaizan-icon.png" alt="" style="width:24px;height:24px;border-radius:6px;">
              <span style="font-size:8px;font-weight:700;color:#171511;">Kaizan joined</span>
            </div>
          </div>'''),
        ('AI Helpers', 'Specialist helpers working 24/7 on every client', '''
          <div style="width:100%;height:150px;background:#FFFFFF;border-radius:12px;box-shadow:0 16px 32px rgba(23,21,17,.1);padding:18px;display:flex;flex-direction:column;gap:10px;justify-content:center;">
            <div style="display:flex;align-items:center;gap:10px;"><span style="width:24px;height:24px;border-radius:999px;background:var(--kz-yellow);display:flex;align-items:center;justify-content:center;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></span><span style="font-size:12px;">Reply drafted - Acme Creative</span></div>
            <div style="display:flex;align-items:center;gap:10px;"><span style="width:24px;height:24px;border-radius:999px;background:var(--kz-yellow);display:flex;align-items:center;justify-content:center;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></span><span style="font-size:12px;">QBR brief compiled - Northwind</span></div>
            <div style="display:flex;align-items:center;gap:10px;"><span style="width:24px;height:24px;border-radius:999px;background:#EDE4C6;display:flex;align-items:center;justify-content:center;"><svg width="11" height="11" viewBox="0 0 24 24" fill="none"><path d="M9 18h6M10 21h4M12 3a6 6 0 00-3.5 10.9c.4.3.5.8.5 1.3V16h6v-.8c0-.5.1-1 .5-1.3A6 6 0 0012 3z" stroke="#8C8878" stroke-width="1.8" stroke-linejoin="round"/></svg></span><span style="font-size:12px;color:#66625A;">Suggested: re-engage Stark Industries</span></div>
          </div>'''),
        ('Client Health Score', 'Relationship health on every account', '''
          <div style="width:100%;height:150px;background:#FFFFFF;border-radius:12px;box-shadow:0 16px 32px rgba(23,21,17,.1);padding:14px 18px;display:flex;flex-direction:column;align-items:center;gap:4px;">
            <div style="align-self:flex-start;font-size:13px;font-weight:700;color:#171511;">Health Score</div>
            <div style="width:88px;height:88px;border-radius:999px;background:conic-gradient(#1FA591 0% 84%,#E3EDE9 84% 100%);display:flex;align-items:center;justify-content:center;">
              <div style="width:70px;height:70px;border-radius:999px;background:#FFFFFF;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;">
                <div style="font-size:20px;font-weight:800;color:#171511;">8.4</div>
                <div style="font-size:8px;font-weight:700;color:#1FA591;background:rgba(31,165,145,.15);padding:2px 7px;border-radius:999px;">THRIVING</div>
              </div>
            </div>
          </div>'''),
        ('Client News', 'Every conversation and commitment in one view', '''
          <div style="width:100%;height:150px;background:#FFFFFF;border-radius:12px;box-shadow:0 16px 32px rgba(23,21,17,.1);padding:18px;display:flex;flex-direction:column;gap:10px;justify-content:center;">
            <div style="display:flex;align-items:center;gap:10px;"><span style="width:24px;height:24px;border-radius:999px;background:var(--kz-yellow);display:flex;align-items:center;justify-content:center;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></span><span style="font-size:13px;">Agenda drafted</span></div>
            <div style="display:flex;align-items:center;gap:10px;"><span style="width:24px;height:24px;border-radius:999px;background:var(--kz-yellow);display:flex;align-items:center;justify-content:center;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></span><span style="font-size:13px;">Metrics compiled</span></div>
            <div style="display:flex;align-items:center;gap:10px;"><span style="width:24px;height:24px;border-radius:999px;background:#EDE4C6;"></span><span style="font-size:13px;color:#66625A;">Deck exported</span></div>
          </div>'''),
        ('Risk Watcher', "Early warnings before a client leaves", '''
          <div style="width:100%;height:150px;background:#FFFFFF;border-radius:12px;box-shadow:0 16px 32px rgba(23,21,17,.1);padding:18px;display:flex;flex-direction:column;gap:10px;justify-content:center;">
            <div style="display:flex;align-items:center;gap:8px;"><span style="width:20px;height:20px;border-radius:999px;background:#E8432B;display:flex;align-items:center;justify-content:center;"><svg width="10" height="10" viewBox="0 0 24 24" fill="none"><path d="M12 3L2 20h20L12 3z" stroke="#FFFFFF" stroke-width="2" stroke-linejoin="round"/><path d="M12 9v5" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round"/></svg></span><span style="font-size:12px;color:#171511;">Acme Creative - sentiment dropping</span></div>
            <div style="display:flex;align-items:center;gap:8px;"><span style="width:20px;height:20px;border-radius:999px;background:var(--kz-yellow);display:flex;align-items:center;justify-content:center;"><svg width="10" height="10" viewBox="0 0 24 24" fill="none"><path d="M12 3L2 20h20L12 3z" stroke="#171511" stroke-width="2" stroke-linejoin="round"/><path d="M12 9v5" stroke="#171511" stroke-width="2" stroke-linecap="round"/></svg></span><span style="font-size:12px;color:#171511;">Northwind - renewal in 14 days</span></div>
            <div style="display:flex;align-items:center;gap:8px;"><span style="width:20px;height:20px;border-radius:999px;background:#E8432B;display:flex;align-items:center;justify-content:center;"><svg width="10" height="10" viewBox="0 0 24 24" fill="none"><path d="M12 3L2 20h20L12 3z" stroke="#FFFFFF" stroke-width="2" stroke-linejoin="round"/><path d="M12 9v5" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round"/></svg></span><span style="font-size:12px;color:#171511;">Stark Industries - champion left</span></div>
          </div>'''),
        ('Expansion Scout', 'Upsell signals the moment they land', '''
          <div style="width:100%;height:150px;background:#FFFFFF;border-radius:12px;box-shadow:0 16px 32px rgba(23,21,17,.1);padding:18px;display:flex;flex-direction:column;justify-content:center;gap:10px;">
            <div style="display:flex;align-items:flex-end;gap:8px;height:70px;">
              <div style="width:20px;height:35%;background:#EDE4C6;border-radius:4px 4px 0 0;"></div>
              <div style="width:20px;height:50%;background:#EDE4C6;border-radius:4px 4px 0 0;"></div>
              <div style="width:20px;height:68%;background:#7FB59E;border-radius:4px 4px 0 0;"></div>
              <div style="width:20px;height:100%;background:#7FB59E;border-radius:4px 4px 0 0;"></div>
            </div>
            <div style="font-size:11px;background:rgba(127,181,158,.18);color:#171511;font-weight:600;padding:5px 9px;border-radius:999px;width:fit-content;">&#9650; +$42k opportunity flagged</div>
          </div>'''),
        ('Reply Drafter', 'Follow-ups written in your voice', '''
          <div style="width:100%;height:150px;background:#FFFFFF;border-radius:12px;box-shadow:0 16px 32px rgba(23,21,17,.1);padding:18px;display:flex;flex-direction:column;gap:8px;justify-content:center;">
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:2px;"><span style="width:20px;height:20px;border-radius:999px;background:#2F5FE0;color:#FFFBF0;font-size:9px;font-weight:700;display:flex;align-items:center;justify-content:center;">JL</span><span style="font-size:12px;font-weight:600;color:#171511;">Reply to Jordan Lee</span></div>
            <div style="height:6px;border-radius:999px;background:#EDE4C6;width:95%;"></div>
            <div style="height:6px;border-radius:999px;background:#EDE4C6;width:80%;"></div>
            <div style="height:6px;border-radius:999px;background:#EDE4C6;width:60%;"></div>
            <div style="font-size:11px;color:#2F5FE0;font-weight:600;margin-top:4px;">&check; Draft ready for review</div>
          </div>'''),
        ('QBR Builder', 'Review decks compiled from real conversations', '''
          <div style="width:100%;height:150px;background:#FFFFFF;border-radius:12px;box-shadow:0 16px 32px rgba(23,21,17,.1);padding:18px;display:flex;align-items:center;justify-content:center;gap:10px;">
            <div style="width:54px;height:76px;background:#EDE4C6;border-radius:6px;transform:rotate(-8deg);"></div>
            <div style="width:58px;height:82px;background:#7C5CFC;border-radius:6px;box-shadow:0 10px 20px rgba(124,92,252,.3);display:flex;align-items:center;justify-content:center;z-index:1;"><svg width="26" height="20" viewBox="0 0 26 20" fill="none"><rect x="1" y="12" width="4" height="7" fill="#FFFFFF" opacity=".8"/><rect x="7" y="7" width="4" height="12" fill="#FFFFFF"/><rect x="13" y="10" width="4" height="9" fill="#FFFFFF" opacity=".8"/><rect x="19" y="3" width="4" height="16" fill="#FFFFFF"/></svg></div>
            <div style="width:54px;height:76px;background:#EDE4C6;border-radius:6px;transform:rotate(8deg);"></div>
          </div>'''),
        ('Stakeholder Map', "See who matters and who's gone quiet", '''
          <div style="width:100%;height:150px;background:#FFFFFF;border-radius:12px;box-shadow:0 16px 32px rgba(23,21,17,.1);padding:18px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;">
            <div style="display:flex;gap:14px;align-items:center;">
              <div style="width:36px;height:36px;border-radius:999px;background:#1FA591;color:#FFFFFF;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;box-shadow:0 0 0 3px rgba(31,165,145,.3);">JL</div>
              <div style="width:36px;height:36px;border-radius:999px;background:#D8D2BE;color:#66625A;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;">PS</div>
              <div style="width:36px;height:36px;border-radius:999px;background:#2F5FE0;color:#FFFFFF;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;box-shadow:0 0 0 3px rgba(47,95,224,.3);">AC</div>
              <div style="width:36px;height:36px;border-radius:999px;background:#D8D2BE;color:#66625A;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;">NW</div>
            </div>
            <div style="font-size:11px;color:#66625A;">2 stakeholders gone quiet</div>
          </div>'''),
        ('Ask Kaizan', 'Ask anything about any client and get cited answers', '''
          <div style="width:100%;height:150px;background:#FFFFFF;border-radius:12px;box-shadow:0 16px 32px rgba(23,21,17,.1);padding:18px;display:flex;flex-direction:column;gap:8px;justify-content:center;">
            <div style="align-self:flex-end;max-width:80%;background:#171511;color:#FFFBF0;font-size:11px;padding:7px 11px;border-radius:999px 999px 4px 999px;">Is Acme at risk?</div>
            <div style="max-width:88%;background:#EDE4C6;color:#171511;font-size:11px;line-height:1.4;padding:7px 11px;border-radius:999px 999px 999px 4px;">Yes - sentiment dropped 18% <span style="color:#66625A;">[Oct 3 call]</span></div>
          </div>'''),
        ('My Voice', 'Writes emails in your tone of voice', '''
          <div style="width:100%;height:150px;background:#FFFFFF;border-radius:12px;box-shadow:0 16px 32px rgba(23,21,17,.1);padding:18px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;">
            <div style="display:flex;align-items:center;gap:4px;height:44px;">
              <div style="width:4px;height:40%;background:#171511;border-radius:999px;"></div>
              <div style="width:4px;height:70%;background:#171511;border-radius:999px;"></div>
              <div style="width:4px;height:100%;background:var(--kz-yellow);border-radius:999px;"></div>
              <div style="width:4px;height:55%;background:#171511;border-radius:999px;"></div>
              <div style="width:4px;height:85%;background:var(--kz-yellow);border-radius:999px;"></div>
              <div style="width:4px;height:35%;background:#171511;border-radius:999px;"></div>
              <div style="width:4px;height:65%;background:#171511;border-radius:999px;"></div>
              <div style="width:4px;height:90%;background:var(--kz-yellow);border-radius:999px;"></div>
              <div style="width:4px;height:45%;background:#171511;border-radius:999px;"></div>
            </div>
            <div style="font-size:11px;color:#66625A;">96% match to your tone</div>
          </div>'''),
    ]
    cards_html = '\n'.join(
        f'<div class="cs-modcard">{visual}'
        f'<div class="cs-modcard-title">{E(title)}</div>'
        f'<p class="cs-modcard-desc">{E(desc)}</p></div>'
        for title, desc, visual in modules
    )
    dots_html = '\n'.join(
        f'<button class="kz-carousel-dot" type="button" aria-label="Show module {i + 1}"></button>'
        for i in range(len(modules))
    )
    return f'''<section class="cs-modules">
      <div class="cs-modules-inner">
        <div class="cs-modules-head">
          <h2 class="cs-modules-title">Explore everything Kaizan does</h2>
        </div>
        <div class="kz-carousel" data-carousel>
          <button class="kz-carousel-arrow is-prev" data-carousel-prev type="button" aria-label="Previous module">&lsaquo;</button>
          <div class="kz-carousel-viewport" data-carousel-viewport>{cards_html}</div>
          <button class="kz-carousel-arrow is-next" data-carousel-next type="button" aria-label="Next module">&rsaquo;</button>
        </div>
        <div class="kz-carousel-dots" data-carousel-dots>{dots_html}</div>
      </div>
    </section>'''


def _cs_integrations_faq_html() -> str:
    """'Works with the tools you already use' icon grid + an FAQ accordion.
    The accordion uses native <details>/<summary> - no JS needed."""
    icons_html = '\n'.join(
        f'<div class="cs-int-icon"><div class="cs-int-icon-box">{INT_LOGOS.get(i["k"], "")}</div>'
        f'<div class="cs-int-icon-label">{E(i["name"])}</div></div>'
        for i in INT_DATA
    )
    faqs = [
        ('Is AI built into Kaizan, or is it an add-on?',
         'AI is the core of Kaizan. Your Helpers work from day one, capturing '
         'conversations, drafting follow-ups and flagging risk and opportunity '
         'without any extra setup.'),
        ('How does Kaizan help prevent client churn?',
         "Kaizan scores the health of every relationship and watches for early "
         "warning signs, like a quiet stakeholder or falling sentiment. You get "
         "an alert and a recommended next step while there's still time to act."),
        ('How much time will my team save?',
         'On average, 5.4 hours per person per week. Kaizan handles meeting '
         'notes, follow-ups, system updates and report prep, so your team can '
         'spend that time with clients.'),
        ('How does Kaizan find upsell opportunities?',
         'It listens for buying signals across every meeting, email and chat, '
         'such as a client asking "do you do analytics?". It then flags the '
         'opportunity and drafts a scoped pitch. Teams see an average 8% '
         'increase in their addressable upsell pool.'),
        ('What are the recommendations based on?',
         "Kaizan's forecasts draw on 11M+ client conversations, "
         "benchmarked against best-in-class client teams, plus the "
         "conversations from your own accounts."),
    ]
    plus = ('<svg class="cs-faq-plus" width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden="true">'
            '<path d="M9 2v14M2 9h14" stroke="var(--kz-yellow)" stroke-width="2" stroke-linecap="round"/></svg>')
    faq_html = '\n'.join(
        f'<details class="cs-faq-item">'
        f'<summary class="cs-faq-summary"><span>{E(q)}</span>{plus}</summary>'
        f'<p class="cs-faq-body">{E(a)}</p>'
        f'</details>'
        for q, a in faqs
    )
    return f'''<section class="cs-integrations">
      <div class="cs-int-inner">
        <h2 class="cs-int-title">Works with the tools you already use</h2>
        <div class="cs-int-grid">{icons_html}</div>
      </div>
      <div class="cs-faq-inner">
        <h2 class="cs-faq-title">Frequently asked questions</h2>
        {faq_html}
      </div>
    </section>'''


def render_confirmation() -> str:
    """/confirmation/ - where the 14-day trial form (home hero) sends the
    visitor after a successful signup, instead of swapping the card in place.
    Mirrors the homepage hero exactly (trial_hero_copy_html / trial_form_html
    share their markup with render_home), but with the card already showing
    the "you're in" state and no live form to resubmit."""
    body = f'''
    {nav_html(1)}

    <section class="kz-hero kz-hero--trial kz-wash-gold-pale">
      {trial_hero_copy_html(1)}
      <div class="kz-trial">
        {TRIAL_SIGNAL_SVG}
        <div class="kz-trial-done">
          {trial_done_inner_html()}
        </div>
      </div>
    </section>

    {footer_html(1)}
    '''
    return page_head('Thanks for signing up', 1,
                     "You're in - check your inbox for the next steps on your 14-day trial.",
                     extra_head='<meta name="robots" content="noindex">') + body + page_foot()


def render_trial_landing() -> str:
    """/14-day-free-trial/ - landing page for every "start my free trial" button. The form is the
    homepage hero's trial_form_html (same fields, progressive reveal, UTM capture and redirect to
    /confirmation/ via trial-form.js), restyled by assets/css/trial-landing.css to match the approved
    colourful design (yellow hero, offset-shadow cards, colour pills, speech bubbles)."""
    I = '../assets/img/trial/'
    def pill(t, c, r):
        return f'<span class="kzt-pill kzt-c-{c}" style="--r:{r}deg">{E(t)}</span>'
    def tag(t, c):
        return f'<span class="kzt-tag kzt-c-{c}">{E(t)}</span>'
    def card(inner, sh):
        return f'<div class="kzt-card kzt-sh-{sh}">{inner}</div>'
    def head(eyebrow, h2, lede=''):
        return (f'<div class="kzt-head"><div class="kzt-eyebrow">{E(eyebrow)}</div><h2>{E(h2)}</h2>'
                + (f'<p class="kzt-lede">{E(lede)}</p>' if lede else '') + '</div>')

    stats = [('10', 'of your most valuable clients', 'yellow'), ('14', 'days to see the full picture', 'green'),
             ('Free', 'every insight and action included', 'blue'),
             ('11M+', 'client conversations: the data points behind Kaizan', 'purple')]
    stats_html = '\n'.join(card(f'<div class="kzt-stat">{E(a)}</div><p>{E(b)}</p>', c) for a, b, c in stats)

    top10 = [('Global Technology Client', 'Expansion discussed on three calls', '8.4', 'Thriving', 'yellow'),
             ('Retail Group Client', 'New client stakeholder joined', '7.1', 'On track', 'green'),
             ('Financial Services Client', 'Budget pressure raised twice', '5.2', 'Building', 'amber'),
             ('Healthcare Client', 'Sentiment down 22%. Renewal in six weeks.', '3.1', 'At risk', 'red'),
             ('Consumer Brand Client', 'Next action: book a strategy review', '6.6', 'On track', 'green')]
    top10_html = '\n'.join(
        f'<div class="kzt-row"><div class="kzt-row-txt"><strong>{E(n)}</strong><span>{E(d)}</span></div>'
        f'<div class="kzt-row-score"><span class="kzt-ring kzt-ring-{c}">{E(sc)}</span>'
        f'<span class="kzt-status kzt-status-{c}">{E(st)}</span></div></div>'
        for n, d, sc, st, c in top10)

    includes = [
        ('Health', 'yellow', 'ink', 'health', 'A CARE health score for every client', 'CARE™ is the Evidence-Based Client Health Standard. Four pillars: Client Satisfaction, Activity with Stakeholders, Relationship Strength and Expansion Opportunities.'),
        ('Risk', 'red', 'red', 'risk', 'Risk signals before the renewal call', 'Know before the renewal. Know before the escalation. See the calls and emails that raised each risk, while there is still time to act.'),
        ('Growth', 'green', 'green', 'growth', 'Growth hiding in delivery conversations', 'Spot the upsell, cross-sell and scope growth your team talks about every week but never logs.'),
        ('Action', 'purple', 'yellow', 'action', 'A next best action for every account', 'A clear, specific action for each client, so the first hour of your week goes where it counts.'),
        ('Coverage', 'blue', 'blue', 'coverage', 'One honest view of every relationship', 'Who is engaged, who has gone quiet and who is missing, across every channel the client uses.'),
        ('Benchmarks', 'yellow', 'purple', 'benchmarks', 'Benchmarks for what healthy looks like', 'See how your accounts compare with the benchmark, so a hunch becomes a conversation your team can have.'),
    ]
    includes_html = '\n'.join(
        card(f'{tag(t, tc)}<img class="kzt-icon" src="{I}{ic}.png" alt="" width="36" height="36">'
             f'<h3>{E(h)}</h3><p>{E(b)}</p>', sh) for t, tc, sh, ic, h, b in includes)

    takeaway = [('1', 'red', 'Protect', 'Which of your 10 are quietly drifting, with the calls and emails behind each signal.'),
                ('2', 'green', 'Grow', 'Where expansion is already being discussed and which stakeholders to bring in.'),
                ('3', 'blue', 'Act', 'A next best action per client and a short list for your next leadership meeting.')]
    takeaway_html = '\n'.join(
        f'<div class="kzt-step"><span class="kzt-num kzt-c-{c}">{n}</span><div><h3>{E(h)}</h3><p>{E(b)}</p></div></div>'
        for n, c, h, b in takeaway)

    evidence = [
        ('96%', 'yellow', 'ink', "of accounts that went on to confirm a cut had more delivery complaints in the client's conversation in the previous 8 weeks than a typical account heading for growth.", '27 of 28 accounts. 24 of the 28 also had a confirmed positive outcome, so this describes cuts in mixed accounts too.'),
        ('93%', 'red', 'red', 'of accounts showed delivery complaints rising 3 or more weeks before the client confirmed a cut.', '25 of 27 accounts, compared with growth accounts rather than every account.'),
        ('42% vs 29%', 'yellow', 'yellow', 'of what clients said was risk in the 8 weeks before a cut, against before growth.', 'Median across 28 accounts heading for a cut and 81 heading for growth.'),
    ]
    evidence_html = '\n'.join(
        card(f'<div class="kzt-bignum kzt-c-{c}">{E(a)}</div><h3 class="kzt-h3-s">{E(b)}</h3><p class="kzt-small">{E(d)}</p>', sh)
        for a, c, sh, b, d in evidence)
    trail = ['In the month before a renewal or upsell, accounts had more meetings already in the diary than usual for that account.',
             'New client people tended to join the conversation in the month before a renewal or upsell.',
             'Kaizan’s read of positive client sentiment rose in the weeks before a renewal or upsell.']
    trail_html = '\n'.join(f'<li>{E(t)}</li>' for t in trail)

    how = [('Day 1', 'yellow', 'ink', 'Choose your 10 clients', 'Pick the accounts that matter most to your revenue and connect the email, calendar and meeting tools your team already uses.'),
           ('Days 2 to 7', 'green', 'green', 'Kaizan reads the relationships', 'Calls, emails and meetings become client memory: sentiment, stakeholders, risks and opportunities for each account.'),
           ('Week 2', 'blue', 'blue', 'Act on what it finds', 'Work through the next best actions and see what shifts in the accounts that matter most.'),
           ('Day 14', 'purple', 'purple', 'Review and decide', 'See the full picture across your top 10, then decide what a rollout across your wider portfolio would look like.')]
    how_html = '\n'.join(card(f'<span class="kzt-when kzt-c-{c}">{E(t)}</span><h3>{E(h)}</h3><p>{E(b)}</p>', sh)
                         for t, c, sh, h, b in how)
    choose = [('Protect', 'red', 'red', 'The ones you cannot afford to lose', 'Your biggest retainers. The accounts where a loss would hurt the most.'),
              ('Renew', 'yellow', 'yellow', 'The ones with a renewal coming up', 'Get a read on the relationship before the renewal conversation starts.'),
              ('Grow', 'green', 'green', 'The ones that could grow, and the quiet one', 'An account with room to expand, and one that has gone quiet and you cannot say why.')]
    choose_html = '\n'.join(card(f'{tag(t, c)}<h3>{E(h)}</h3><p>{E(b)}</p>', sh) for t, c, sh, h, b in choose)
    tools = ['Gmail', 'Outlook', 'Slack', 'Microsoft Teams', 'Zoom', 'Google Meet', 'HubSpot', 'Salesforce', 'Notion']
    faqs = [('What do I get in the free trial?', 'Full use of Kaizan on 10 of your most valuable clients for 14 days: a CARE health score, risk signals, growth opportunities, stakeholder coverage, benchmarks and next best actions for each account.'),
            ('Which clients should I choose?', 'The accounts that matter most to your revenue. Many teams pick the clients they cannot afford to lose, one with a renewal coming up, one with room to grow and one that has gone quiet.'),
            ('What does Kaizan read?', 'Kaizan builds client memory from the calls, emails and meetings you connect for your 10 clients, so every insight points back to the conversation that raised it.'),
            ('Is Kaizan a note-taker?', 'No. Kaizan is a client success platform. It turns client conversations into evidence about health, risk and growth, then tells your team what to do next.'),
            ('What happens at the end of the 14 days?', 'You decide. We will walk through what Kaizan found across your 10 clients and, if it is useful, what a rollout across your wider portfolio would look like.')]
    faq_html = '\n'.join(f'<details><summary>{E(q)}</summary><p>{E(a)}</p></details>' for q, a in faqs)
    faq_ld = {'@type': 'FAQPage', 'mainEntity': [
        {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in faqs]}
    btn = '<a class="kzt-btn" href="#trial">Start my free trial</a>'
    body = f"""
    {nav_html(1)}

    <section class="kzt-hero">
      <div class="kzt-hero-in">
        <div class="kzt-hero-copy">
          <span class="kzt-badge">14-day free trial</span>
          <h1>Put Kaizan to work on your <mark>10 most valuable clients</mark>. Free for 14 days.</h1>
          <p class="kzt-hero-lede">Connect the clients you can least afford to lose. Kaizan reads the calls, emails and meetings, then shows you where each relationship stands, what is at risk, where growth is hiding and what to do next.</p>
          <ul class="kzt-hero-list">
            <li><span><strong>10 clients, fully analysed.</strong> Your most valuable accounts, not a demo dataset.</span></li>
            <li><span><strong>A health read on every one.</strong> CARE score, risk signals and growth opportunities.</span></li>
            <li><span><strong>A next best action for each account,</strong> ready to use this week.</span></li>
          </ul>
          <div class="kzt-pills">{pill('Risk caught early', 'red', -2)}{pill('Growth found', 'green', 2)}{pill('Next action ready', 'blue', -1.5)}{pill('CARE score', 'purple', 2.5)}</div>
        </div>
        <div class="kz-trial-col" id="trial">
          {trial_form_html(1)}
        </div>
      </div>
    </section>

    <section class="kzt-sec kzt-sec--tight"><div class="kzt-wrap"><div class="kzt-row4">{stats_html}</div></div></section>

    <section class="kzt-sec"><div class="kzt-wrap kzt-split">
      <div class="kzt-split-copy">
        <div class="kzt-eyebrow">What you will see</div>
        <h2>Your top 10, on one honest page</h2>
        <p class="kzt-lede">Every client gets a CARE score, the signal behind it and the action to take. You see who is thriving, who is building and who is at risk, before the renewal call.</p>
        <div class="kzt-pills kzt-pills--sm">{pill('Thriving', 'yellow', -1)}{pill('On track', 'green', 1.5)}{pill('Building', 'blue', -1.5)}{pill('At risk', 'red', 1)}</div>
      </div>
      <div class="kzt-demo">
        <div class="kzt-bubble kzt-bubble--tr">Renewal in six weeks</div>
        <div class="kzt-bubble kzt-bubble--bl">Next action ready</div>
        <div class="kzt-demo-card">
          <div class="kzt-demo-head"><span class="kzt-demo-title"><img src="../assets/img/kaizan-icon.png" alt="" width="32" height="32">Your top 10</span><span class="kzt-demo-note">Example view, 5 of 10 shown</span></div>
          {top10_html}
        </div>
      </div>
    </div></section>

    <section class="kzt-sec" id="what"><div class="kzt-wrap">
      {head('What the trial includes', 'Your most valuable clients, read properly for the first time', 'Most teams judge client health monthly, from memory, one account manager at a time. For 14 days, Kaizan does it continuously, from the evidence, across all 10 of your clients.')}
      <div class="kzt-grid">{includes_html}</div>
      <div class="kzt-tools"><strong>Works with the tools your team already uses:</strong>{''.join(f'<span>{E(t)}</span>' for t in tools)}</div>
    </div></section>

    <section class="kzt-sec kzt-sec--gold"><div class="kzt-wrap">
      {head('What you take away', 'Insights and actions you can use straight away', 'The trial is not a tour of the product. By day 14 you hold a real view of your most important accounts and a plan for each.')}
      <div class="kzt-grid kzt-grid--2">
        <div class="kzt-card kzt-sh-ink kzt-cream kzt-steps">{takeaway_html}</div>
        <div class="kzt-card kzt-sh-ink kzt-cream"><h3 class="kzt-h3-l">Protect and grow revenue from the clients you already have</h3><p>Winning a new client costs far more than keeping one. Ten accounts is enough to show you where your revenue is safe, where it is exposed and where it can grow.</p></div>
      </div>
      <div class="kzt-cta">{btn}</div>
    </div></section>

    <section class="kzt-sec" id="evidence"><div class="kzt-wrap">
      {head('Why it matters', 'The warning signs show up weeks before the client says a word', 'Kaizan analysed 302 client accounts across 22 organisations. Before a client confirmed a cut, the signals were already in the conversation.')}
      <div class="kzt-grid">{evidence_html}</div>
      <div class="kzt-grid kzt-grid--2 kzt-trailrow">
        <div class="kzt-card kzt-sh-yellow kzt-dark"><h3 class="kzt-h3-l">Client loss is rarely a surprise to the client. It is a surprise to the service provider.</h3><p>45% of marketers said lack of proactivity was the number one reason they reviewed agencies. Proactivity is a visibility problem.</p><p class="kzt-small">Source: RSW/US 2024 New Year Outlook, via the Kaizan Client Health Playbook.</p></div>
        <div class="kzt-trail"><h3>And growth leaves a trail too</h3><ul>{trail_html}</ul></div>
      </div>
      <p class="kzt-source">Source: Kaizan analysis of 302 client accounts across 22 organisations, February to November 2026. A cut is a client-confirmed partial or full termination. Findings describe what happens before an outcome, not what causes it. <a href="/resources/contact-spread-before-cuts/">See the research</a></p>
    </div></section>

    <section class="kzt-sec kzt-sec--white" id="how"><div class="kzt-wrap">
      {head('How the 14 days work', 'From sign-up to a clear view of your top 10')}
      <div class="kzt-grid kzt-grid--4">{how_html}</div>
    </div></section>

    <section class="kzt-sec"><div class="kzt-wrap">
      {head('Choosing your 10', 'Not sure which 10 clients to start with?')}
      <div class="kzt-grid">{choose_html}</div>
    </div></section>

    <section class="kzt-sec kzt-sec--white kzt-sec--faq" id="faq"><div class="kzt-faq">
      {head('FAQs', 'Questions before you start')}
      <div class="kzt-faq-list">{faq_html}</div>
    </div></section>

    <section class="kzt-sec kzt-sec--gold"><div class="kzt-final">
      <h2>See your 10 most valuable clients clearly. Free for 14 days.</h2>
      <p class="kzt-lede">Protect and grow revenue from the clients you already have. Start with the ones that matter most.</p>
      <div class="kzt-pills kzt-pills--sm">{pill('Protect', 'red', -2)}{pill('Grow', 'green', 2)}{pill('Act', 'blue', -1.5)}</div>
      {btn}
    </div></section>

    {footer_html(1)}
    """
    desc = ('Start your free 14-day Kaizan trial on your 10 most valuable clients: CARE health scores, '
            'risk signals, growth opportunities and a next best action for every account.')
    extra_head = (f'<link rel="stylesheet" href="../assets/css/trial-landing.css{asset_v("assets/css/trial-landing.css")}">'
                  f'<script defer src="../assets/js/trial-form.js{asset_v("assets/js/trial-form.js")}"></script>'
                  + ld_script([ld_webpage('14-Day Free Trial', desc), faq_ld], ident='trial-landing'))
    return page_head('14-Day Free Trial', 1, desc, extra_head=extra_head) + body + page_foot()


# AI Helpers tab icons. The heart and gear are drawn as SVG because phones
# (iOS especially) render the ❤ / ⚙ characters as colour emoji.
HELPER_ICON_HEART = '<svg width="26" height="26" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/></svg>'
HELPER_ICON_GEAR = '<svg width="26" height="26" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M19.14 12.94c.04-.3.06-.61.06-.94 0-.32-.02-.64-.07-.94l2.03-1.58c.18-.14.23-.41.12-.61l-1.92-3.32c-.12-.22-.37-.29-.59-.22l-2.39.96c-.5-.38-1.03-.7-1.62-.94l-.36-2.54c-.04-.24-.24-.41-.48-.41h-3.84c-.24 0-.43.17-.47.41l-.36 2.54c-.59.24-1.13.57-1.62.94l-2.39-.96c-.22-.08-.47 0-.59.22L2.74 8.87c-.12.21-.08.47.12.61l2.03 1.58c-.05.3-.09.63-.09.94s.02.64.07.94l-2.03 1.58c-.18.14-.23.41-.12.61l1.92 3.32c.12.22.37.29.59.22l2.39-.96c.5.38 1.03.7 1.62.94l.36 2.54c.05.24.24.41.48.41h3.84c.24 0 .44-.17.47-.41l.36-2.54c.59-.24 1.13-.56 1.62-.94l2.39.96c.22.08.47 0 .59-.22l1.92-3.32c.12-.22.07-.47-.12-.61l-2.01-1.58zM12 15.6c-1.98 0-3.6-1.62-3.6-3.6s1.62-3.6 3.6-3.6 3.6 1.62 3.6 3.6-1.62 3.6-3.6 3.6z"/></svg>'


def render_product() -> str:
    p = relpath(1)

    # ── Pillar media: looping persona GIFs. Each GIF frame doubles as a
    # scroll-animation anchor: a bubble "launches" from one GIF and travels
    # down into the next, reusing the home page's initPbConnectors engine
    # (assets/js/site.js), same #sceneRoot / launchZone* / bubbleOrigin* /
    # bubbleDest* / .connA|B|C contract, so no JS change is needed.
    def _anchor(aid: str, edge: str) -> str:
        pos = 'top:0;' if edge == 'top' else 'bottom:0;'
        return (f'<span id="{aid}" aria-hidden="true" '
                f'style="position:absolute;{pos}left:50%;width:1px;height:1px;"></span>')

    # Loop frame colour. Set to black per request; swap back to the bubble
    # palette ['#2F5FE0', '#1FA591', '#7C5CFC', '#E8432B'] to re-colour them.
    FRAME_COLORS = ['#0A0A0A', '#0A0A0A', '#0A0A0A', '#0A0A0A']

    def _media(persona_slug: str, stem: str, label: str,
               zone_id: str = '', anchors: str = '', frame: str = '') -> str:
        # Prefer a lightweight looping <video> (MP4) when present; fall back to
        # the raw GIF. Videos play/pause in-view via initReel (data-play-inview).
        # The MP4s live under a product-only path so the /for/ persona pages
        # (which read assets/img/personas/) keep using their GIFs untouched.
        rel_mp4 = f'assets/video/roles/{persona_slug}-{stem}.mp4'
        rel_gif = f'assets/img/personas/{persona_slug}/{stem}.gif'
        zid = f' id="{zone_id}"' if zone_id else ''
        style = f' style="background:{frame}"' if frame else ''
        if (ROOT / rel_mp4).exists():
            inner = (f'<video src="{p}{rel_mp4}{asset_v(rel_mp4)}" muted loop '
                     f'playsinline preload="none" data-play-inview '
                     f'aria-label="{E(label)}"></video>')
        else:
            inner = (f'<img src="{p}{rel_gif}{asset_v(rel_gif)}" '
                     f'alt="{E(label)}" loading="lazy">')
        return f'<div class="kz-prod-media"{zid}{style}>{inner}{anchors}</div>'

    # Traveler bubbles (3 per leg) that glide between the GIFs as you scroll.
    def _travelers() -> str:
        # Two legs chain the three graphic pillars (AI Assistant → CARE →
        # Client 360). The AI Helpers tabbed section sits between pillars 1 and 2
        # without an anchor, so the bubbles glide past it.
        legs = [
            ('connA', [('#2F5FE0', 46, 34), ('#1FA591', 40, 30), ('#FFB900', 36, 27)]),
            ('connB', [('#1FA591', 46, 34), ('#7C5CFC', 40, 30), ('#E8432B', 36, 27)]),
        ]
        out = []
        for cls, bubbles in legs:
            for bg, w, h in bubbles:
                dark = bg == '#FFB900'
                l1 = 'rgba(23,21,17,.55)' if dark else 'rgba(255,255,255,.9)'
                l2 = 'rgba(23,21,17,.4)' if dark else 'rgba(255,255,255,.65)'
                out.append(
                    f'<div class="bubbleTraveler {cls}" aria-hidden="true" '
                    f'style="background:{bg};width:{w}px;height:{h}px;z-index:1;'
                    f'box-shadow:0 10px 24px rgba(0,0,0,.28);">'
                    f'<span class="travelerLine" style="top:9px;background:{l1};"></span>'
                    f'<span class="travelerLine" style="top:16px;right:14px;background:{l2};"></span>'
                    f'</div>')
        return '\n'.join(out)

    def _feats_dropdown(items, group: str) -> str:
        """Features as an exclusive accordion (<details name>): titles show,
        each description drops down on click; all start closed."""
        return '\n'.join(
            f'<details class="kz-prod-drop" name="{group}">'
            f'<summary><span class="t">{E(t)}</span><span class="tg" aria-hidden="true"></span></summary>'
            f'<p>{E(d)}</p></details>'
            for t, d in items
        )

    def _pillar(num, pid, eyebrow, h2_html, copy, feats, media, reverse=False) -> str:
        rev = ' is-reverse' if reverse else ''
        return f'''
    <section class="kz-section kz-prod-pillar{rev}" id="{pid}">
      <div class="kz-prod-pillar-text">
        <div class="kz-eyebrow">{E(eyebrow)}</div>
        <h2 class="kz-h2 kz-h2-lg">{h2_html}</h2>
        <p class="kz-lede">{copy}</p>
        <div class="kz-prod-drops">{_feats_dropdown(feats, pid + '-feats')}</div>
      </div>
      {media}
    </section>'''

    # ── Pillar data (copy unchanged from the previous product page) ──────────
    asst_features = [
        ('Joins every call', 'Teams · Zoom · Google Meet · in-person uploads.'),
        ('Decisions, not transcripts', 'Action items, owners and dates. The shape of work.'),
        ('Does the work',
         'Recaps, follow-ups, status notes, CRM hygiene, brief-backs. Humans approve what matters; the rest just gets done.'),
        ('Sounds like you',
         'Reads every doc, deck and Slack thread for each client, so every draft fits their preferred style and sounds like you, not a template.'),
    ]

    helper_packs = [
        ('ROI Helpers', 'Grow client ROI, spot where the work itself is leaking value and suggest the lift.'),
        ('Relationship Helpers', 'Deepen relationship strength, catch silence, dormant champions and thin coverage.'),
        ('Growth Helpers', 'Proactive client growth, turn an off-hand cue into the next right move, this week.'),
        ('Custom Helpers', 'Build your own, describe the outcome; Kaizan assembles the agent on your data.'),
    ]

    care_dims = [
        ('Client sentiment', 'How the client actually feels about the work: tone, effort, intent, pulled from every email, call and review.'),
        ('Account activity', 'Volume, velocity and seniority of two-way contact. Catches drift before the client feels it.'),
        ('Relationship coverage', 'Who you know, how senior, how warm. Spots thin coverage and dormant champions early.'),
        ('Engagement growth', 'Where the scope can deepen: capability gaps, brief widenings, exec asks.'),
    ]

    c360_feats = [
        ('Always-on research', 'Re-checks every client every day. No briefs to commission.'),
        ('Routed to Helpers', 'Context lands in the right Helper, not in a buried report.'),
        ('Source-backed', 'Every claim links to the article, filing or post it came from.'),
        ('Your watch-list', 'Tag what matters per account: comp moves, hiring, M&A.'),
    ]

    # ── AI Helpers: original tabbed interface, one looping video per helper ──
    helpers = [
        dict(k='$', name='ROI Helpers', tag='Grow client ROI', video='assets/video/helpers/roi.mp4', color='#2F5FE0',
             blurb='Agents that read every piece of work, every brief, deck, recap, deliverable, call, across every client, and tell you where the work itself is leaking value. They benchmark across the book, then suggest exactly what would lift output for that one client.',
             evidence='Helpers compare each client&rsquo;s work against the patterns your best work follows, pulled live from your docs, decks, transcripts and outcomes. Continuously learning, so the suggestion for Acme on Friday is sharper than the one on Monday.'),
        dict(k=HELPER_ICON_HEART, name='Relationship Helpers', tag='Deepen relationship strength', video='assets/video/helpers/relationship.mp4', color='#E8432B',
             blurb='Agents that map every stakeholder and act on the gaps. They catch silence, dormant champions and thin coverage, and write the warm re-intro before your weekly review.',
             evidence='Trained on your conversations: who replies fast, who goes quiet, what tone your champions actually use. The longer you run it, the more the helpers sound like your best AM at their best moment.'),
        dict(k=HELPER_ICON_GEAR, name='Growth Helpers', tag='Proactive client growth', video='assets/video/helpers/growth.mp4', color='#1FA591',
             blurb='Agents that listen for the moment a client says something they didn&rsquo;t mean as a buying signal, and turn it into a proactive, client-specific suggestion. Not generic upsell. The next right move for that client, this week.',
             evidence='Suggestions are specific to that client&rsquo;s objectives, history and tone, not a template. Helpers read every conversation across every account, so a cue heard on a Wednesday call shows up as a written-up move on Thursday morning.'),
        dict(k='+', name='Custom Helpers', tag='Build your own', video='assets/video/helpers/custom.mp4', color='#FFB900',
             blurb='Spin up a helper grounded in your data and your objective: onboarding QA, exec read-outs, pitch prep, capacity planning. Describe the outcome; Kaizan assembles the agent.',
             evidence='Custom helpers inherit the same private memory: every doc, deck, call and Slack channel you connect. They keep learning from your outcomes, so each run is more personalised to that client&rsquo;s objectives than the last.'),
    ]
    helpers_tabs = '\n'.join(
        f'''<button type="button" class="kz-helpers-tab{" is-active" if i == 0 else ""}" data-helper-tab>
          <span class="glyph" style="background:{h["color"]};color:#FFFBF0;">{h["k"] if h["k"].startswith("<svg") else E(h["k"])}</span>
          <div><div class="label">{E(h["tag"])}</div></div>
        </button>''' for i, h in enumerate(helpers)
    )

    def helper_panel(h, i):
        return f'''<div class="kz-helpers-detail" data-helper-panel>
          <div>
            <div class="name">{E(h["name"])}</div>
            <div class="blurb">{h["blurb"]}</div>
            <div class="behaviour" style="--theme:{h["color"]};">
              <div class="behaviour-label">How it behaves</div>
              <div class="body">{h["evidence"]}</div>
            </div>
          </div>
          <div class="kz-helper-video">
            <video src="{p}{h["video"]}{asset_v(h["video"])}" muted loop playsinline autoplay
                   preload="none" data-play-inview aria-label="{E(h["name"])} in action"></video>
          </div>
        </div>'''
    helpers_panels = '\n'.join(helper_panel(h, i) for i, h in enumerate(helpers))

    helpers_section = f'''
    <section class="kz-helpers" id="care" data-helpers>
      <div style="max-width:900px;">
        <div class="kz-eyebrow">AI Helpers</div>
        <h2 class="kz-h2 kz-h2-lg" style="margin-top:12px;max-width:900px;">AI Helpers built for client growth,<br>acting around the clock.</h2>
        <p class="kz-lede" style="margin-top:18px;max-width:720px;">
          Three packs of AI Helpers, plus your own. Every helper is grounded in your company data:
          docs, decks, transcripts, Slack, CRM, email. They keep learning from every new conversation,
          so the output gets more personal to each client&rsquo;s objectives the longer you run them.
        </p>
      </div>
      <div class="kz-helpers-tabs">{helpers_tabs}</div>
      {helpers_panels}
    </section>'''

    _ai_rel = 'assets/video/product/ai-assistant.mp4'
    ai_media = (
        f'<div class="kz-prod-media" style="background:{FRAME_COLORS[0]};">'
        f'<video src="{p}{_ai_rel}{asset_v(_ai_rel)}" muted loop playsinline '
        f'preload="metadata" data-play-on-scroll '
        f'poster="{p}assets/video/product/ai-assistant-poster.jpg{asset_v("assets/video/product/ai-assistant-poster.jpg")}" '
        f'aria-label="AI Assistant"></video></div>'
    )
    pillar_assistant = _pillar('01', 'ai-assistant', 'AI Assistant',
        'Every meeting captured.<br><span class="kz-mark">The work, done.</span>',
        'The AI Assistant joins every call and turns it into structured, searchable memory '
        'by client, automatically. Decisions, owners, deadlines, sentiment. Then it ships the '
        'work behind the meeting: recaps, follow-ups, status notes, CRM hygiene. Humans approve '
        'what matters; the rest just gets done.',
        asst_features,
        ai_media,
        reverse=False)
    # CARE: original two-column layout, copy on the left, a 2×2 grid of
    # dimension cards on the right, each card holding its own looping video.
    # Each card: theme colour matches its video's radar "heatmap" colour; the
    # video is cropped to just the radar, and the score is surfaced top-right.
    care_cards_data = [
        ('C', 'Client satisfaction',
         'How the client actually feels about the work: tone, effort, intent, pulled from every email, call and review.',
         'satisfaction', '#2F5FE0', '6.9'),
        ('A', 'Activity with stakeholders',
         'Volume, velocity and seniority of two-way contact. Catches drift before the client feels it.',
         'activity', '#E8432B', '9.3'),
        ('R', 'Relationship strength',
         'Who you know, how senior, how warm. Spots thin coverage and dormant champions before the work suffers.',
         'relationship', '#7C5CFC', '7.5'),
        ('E', 'Expansion opportunities',
         'Where the scope can deepen: capability gaps, brief widenings, exec asks. Pulled from the language clients actually use.',
         'expansion', '#1FA591', '4.8'),
    ]
    care_cards_html = '\n'.join(
        f'''<div class="kz-care-card" id="care-{vid}" style="--theme:{color};">
          <div class="top">
            <div class="glyph">{E(k)}</div>
            <div class="label">{E(name)}</div>
          </div>
          <div class="desc">{E(desc)}</div>
          <div class="kz-care-video">
            <video src="{p}assets/video/care/{vid}.mp4{asset_v(f'assets/video/care/{vid}.mp4')}"
                   muted loop playsinline preload="none" data-hover-play
                   poster="{p}assets/video/care/{vid}-poster.jpg{asset_v(f'assets/video/care/{vid}-poster.jpg')}"
                   aria-label="{E(name)}"></video>
          </div>
        </div>''' for i, (k, name, desc, vid, color, score) in enumerate(care_cards_data)
    )
    pillar_care = f'''
    <section class="kz-section" id="health-model">
      <div class="kz-eyebrow">Client Health Model</div>
      <h2 class="kz-h2 kz-h2-lg" style="margin-top:12px;max-width:900px;">A self-learning client relationships score, <span class="kz-mark">grounded in your data.</span></h2>
      <p class="kz-lede" style="margin-top:18px;max-width:760px;">The unifying score across every Helper.
        It measures relationship health and client satisfaction against what good looks like
        across similar firms, and learns from your won pitches, kept clients and lost briefs what
        predicts a healthy engagement in your company. Not a biased RAG status. Re-tuned weekly
        against your data.</p>
      <div class="kz-care-grid kz-care-grid-lg" data-swipe-row id="launchZoneB" style="position:relative;margin-top:48px;">
        {_anchor('bubbleDestA', 'top')}{_anchor('bubbleOriginB', 'bottom')}
        {care_cards_html}
      </div>
    </section>'''
    _news_rel = 'assets/video/product/client-news.mp4'
    pillar_c360 = f'''
    <section id="client-360" class="kz-client-news">
      <div class="kz-client-news-media">
        <video src="{p}{_news_rel}{asset_v(_news_rel)}" muted loop playsinline
               preload="metadata" data-play-inview
               poster="{p}assets/video/product/client-news-poster.jpg{asset_v('assets/video/product/client-news-poster.jpg')}"
               aria-label="Client News"></video>
      </div>
      <div class="kz-client-news-text">
        <div class="kz-eyebrow">Client News</div>
        <h2 class="kz-h2 kz-h2-lg">Market research on every client. <span class="kz-mark">Always-on context.</span></h2>
        <p class="kz-lede" style="margin-top:18px;">Client News continuously researches every
          account (funding, hiring, exec moves, competitor noise, earnings tone, product launches)
          and feeds it into the Helpers as live ground truth. So when CARE&trade; drops, you don&rsquo;t
          just know <em>that</em> something changed: you know <em>what</em>.</p>
        <div class="kz-prod-drops">{_feats_dropdown(c360_feats, 'client-news-feats')}</div>
      </div>
    </section>'''

    # Section order: AI Assistant → AI Helpers (tabbed) → CARE → Client News.
    # (Scroll-bubble animation removed per request, plain sections now.)
    pillars_html = f'{pillar_assistant}\n{helpers_section}\n{pillar_care}\n{pillar_c360}'

    # ── "See how we can help you", interactive role selector. Click a role
    # and its three loops reveal with a staggered animation (initRoles in
    # assets/js/site.js). Only one role's loops are in view at a time, so the
    # page stays short. ──────────────────────────────────────────────────────
    def _role_card(role, idx, name, desc, slug, color):
        return f'''
        <figure class="kz-role-card">
          {_media(slug, f'0{idx + 1}', f'{role}, {name}', frame=color)}
          <figcaption class="kz-role-card-body">
            <h4 class="kz-role-card-title">{E(name)}</h4>
            <p class="kz-role-card-desc">{E(desc)}</p>
          </figcaption>
        </figure>'''

    role_tabs, role_panels = [], []
    card_n = 0  # running index so the blue/green/purple/red palette cycles across all cards
    for ri, (slug, label) in enumerate(PERSONA_LIST):
        pdata = PERSONAS[slug]
        is_first = ri == 0
        role_tabs.append(
            f'<button class="kz-roles-tab{" is-active" if is_first else ""}" '
            f'type="button" data-role-tab>{E(label)}</button>'
        )
        card_htmls = []
        for i, (nm, ds) in enumerate(pdata['products']):
            card_htmls.append(_role_card(label, i, nm, ds, slug, FRAME_COLORS[card_n % len(FRAME_COLORS)]))
            card_n += 1
        cards = '\n'.join(card_htmls)
        role_panels.append(
            f'<div class="kz-roles-panel{" is-active" if is_first else ""}" data-role-panel>'
            f'<div class="kz-roles-grid" data-swipe-row>{cards}</div></div>'
        )
    roles_tabs_html = '\n'.join(role_tabs)
    roles_panels_html = '\n'.join(role_panels)

    # ── Hero pillar quick-links ─────────────────────────────────────────────
    pillar_hero = [
        ('01', 'AI Assistant', 'Captures every meeting. Ships the work behind it.', 'ai-assistant'),
        ('02', 'AI Helpers', 'Outcome-shaped agents that actually act.', 'care'),
        ('03', 'Client Health Model', 'Self-learning relationship score.', 'health-model'),
        ('04', 'Client News', 'Market context for every account.', 'client-360'),
    ]
    _bubble_colors = ['#2F5FE0', '#1FA591', '#7C5CFC', '#E8432B']  # blue, green, purple, red
    pillar_nav_html = '\n'.join(
        f'<a class="kz-pillar-bubble" href="#{pid}" style="--bub:{_bubble_colors[i % 4]};">'
        f'<span class="title">{E(t)}</span><span class="bdesc">{E(d)}</span></a>'
        for i, (n, t, d, pid) in enumerate(pillar_hero)
    )

    # ── How it works pipeline (unchanged) ───────────────────────────────────
    pipeline_steps = [
        ('01', 'Ingest', 'Gmail, Outlook, Teams, Zoom, Slack, HubSpot, Salesforce. Zero-retention by default.'),
        ('02', 'Analyse', 'Client health scoring runs continuously. Sentiment, activity, coverage, growth.'),
        ('03', 'Act', 'Helpers draft, chase, schedule, summarise. Humans approve what matters.'),
        ('04', 'Learn', 'Outcomes feed back: what predicts a healthy engagement, per segment, per team.'),
    ]
    pipeline_html = '\n'.join(
        f'<div class="kz-pillar-bubble" style="--bub:{_bubble_colors[i % 4]};">'
        f'<span class="title">{E(t)}</span><span class="bdesc">{E(d)}</span></div>'
        for i, (n, t, d) in enumerate(pipeline_steps)
    )

    trust_items = [
        ('SOC 2 Type II', 'Independently audited. Report available under NDA.'),
        ('Zero retention', 'Your conversations never train foundation models.'),
        ('UK data residency', 'Kaizan\'s own software is UK only. Some third-party providers store their data in the U.S. or Europe.'),
        ('MCP + REST API', 'Wire Kaizan into your own agents and tools.'),
        ('SSO + SCIM', 'Okta, Azure AD, Google Workspace. Managed provisioning.'),
        ('Per-role access', 'Scoped by account, team or client. Never leaky.'),
    ]
    _check = ('<svg width="14" height="11" viewBox="0 0 14 11" fill="none" aria-hidden="true">'
              '<path d="M1 5.6L5 9.6L13 1.4" stroke="#171511" stroke-width="2.4" '
              'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    trust_html = '\n'.join(
        f'<div class="kz-trust-card">'
        f'<span class="kz-trust-ico">{_check}</span>'
        f'<h4>{E(t)}</h4><p>{E(d)}</p></div>'
        for t, d in trust_items
    )

    # ── Quote carousel (home-style; powered by the shared carousel engine) ───
    qcards = '\n'.join(
        f'<figure class="kz-qcard">'
        f'<div class="kz-qcard-body"><q>{E(qq["q"])}</q></div>'
        f'<figcaption>{portrait(qq["name"], qq["role"], qq["co"], tone=qq.get("tone", "warm"), depth=1, quote=qq["q"])}</figcaption>'
        f'</figure>'
        for qq in QUOTES
    )
    qdots = '\n'.join(
        f'<button class="kz-carousel-dot" type="button" aria-label="Show quote {i + 1}"></button>'
        for i in range(len(QUOTES))
    )

    body = f'''
    {nav_html(1, active='Product')}

    <!-- HERO -->
    <section class="kz-section-tight" id="product-hero">
      <div class="kz-eyebrow">PRODUCT · CLIENT SUCCESS SOFTWARE</div>
      <h1 class="kz-h1 kz-h1-xl" style="margin-top:20px;max-width:1180px;">
        Client success software for <span class="kz-mark" style="white-space:nowrap">AI-first</span><br>
        client service teams.
      </h1>
      <div class="kz-product-hero-row">
        <p class="kz-lede" style="max-width:640px;">
          The AI Assistant captures and unifies every meeting, chat and email.
          The CARE&trade; Client Health Model scores every relationship.
          AI Helpers act on every client for you.
          Client News shares market intel that affects clients.
          Together they form a system of truth and action for your client teams.
        </p>
        <div class="cta kz-cta-stack">
          <a class="kz-btn kz-btn-yellow" style="padding:14px 22px;" href="/demo/">Book a demo</a>
          {watch_video_btn(1, 'kz-btn kz-btn-yellow', 'padding:14px 22px;')}
        </div>
      </div>
      <div class="kz-pillar-bubbles kz-reveal-row" data-reveal-row>
        {pillar_nav_html}
      </div>
    </section>

    <!-- FOUR PILLARS -->
    {pillars_html}

    <!-- SEE HOW WE CAN HELP YOU (interactive role selector) -->
    <section class="kz-section kz-roles" data-roles>
      <h2 class="kz-h2 kz-h2-lg" style="max-width:880px;">See how we can help you.</h2>
      <p class="kz-lede" style="margin-top:18px;max-width:640px;">
        Pick your role to see how Kaizan fits into your day.
      </p>
      <div class="kz-roles-tabs">{roles_tabs_html}</div>
      <div class="kz-roles-panels">{roles_panels_html}</div>
    </section>

    <!-- HOW IT WORKS -->
    <section class="kz-section" id="how-it-works">
      <div class="kz-eyebrow">How it works</div>
      <h2 class="kz-h2" style="margin-top:10px;max-width:820px;">
        From conversation → signal → action, in minutes.
      </h2>
      <div class="kz-pillar-bubbles kz-reveal-row" data-reveal-row style="margin-top:36px;">{pipeline_html}</div>
    </section>

    <!-- ENTERPRISE TRUST -->
    <section class="kz-trust" id="security">
      <div class="kz-trust-grid">
        <div>
          <div class="kz-eyebrow">Built for enterprise</div>
          <h2 class="kz-h2" style="margin-top:10px;">Your conversations, your data, your control.</h2>
        </div>
        <div class="kz-trust-cards">{trust_html}</div>
      </div>
    </section>

    <!-- INTEGRATIONS anchor (used by mega-menu) -->
    <section class="kz-section-tight" id="integrations">
      <div class="kz-eyebrow">Integrations</div>
      <h2 class="kz-h3" style="margin-top:10px;font-size:24px;max-width:820px;">
        Native connectors for the tools your team already lives in.
      </h2>
      <p class="kz-lede" style="margin-top:14px;max-width:720px;">
        {E(', '.join(INTEGRATIONS))}, plus webhooks and a REST/MCP API for everything else. <a href="/integrations/" style="color:var(--kz-ink);font-weight:600;">View all integrations →</a>
      </p>
    </section>

    <!-- FAQ anchor (placeholder) -->
    <section class="kz-section-tight" id="faqs">
      <div class="kz-eyebrow">FAQs</div>
      <h2 class="kz-h3" style="margin-top:10px;font-size:24px;max-width:820px;">
        Common questions, ranked by how often a security review asks them.
      </h2>
      <p class="kz-lede" style="margin-top:14px;max-width:720px;">
        Answers ship with our security review pack. <a href="/demo/" style="color:var(--kz-ink);font-weight:600;">Request the pack →</a>
      </p>
    </section>

    <!-- PRICING anchor (placeholder) -->
    <section class="kz-section-tight" id="pricing">
      <div class="kz-eyebrow">Get a Quote</div>
      <h2 class="kz-h3" style="margin-top:10px;font-size:24px;max-width:820px;">
        Unlimited users on every plan.
      </h2>
      <p class="kz-lede" style="margin-top:14px;max-width:720px;">
        Annual contract, unlimited users on every plan and a free 14-day trial first. Get a quote built on your own figures. Book a
        demo to plan for the next quarter, align to revenue goals, and improve cost-to-serve
        efficiency. <a href="/14-day-free-trial/" style="color:var(--kz-ink);font-weight:600;">Start my free trial →</a>
      </p>
    </section>

    <!-- CTA -->
    <section class="kz-cta-band kz-cta-band-md">
      <h2 class="head">Put the helpers to work.</h2>
      <div class="actions">
        <a class="kz-btn kz-btn-black" style="padding:14px 24px;font-size:15px;" href="/demo/">Book a demo</a>
      </div>
    </section>

    {footer_html(1)}
    '''
    p = relpath(1)
    prod_head = (
        f'<link rel="stylesheet" href="{p}assets/css/product.css{asset_v("assets/css/product.css")}">'
        f'<script defer src="{p}assets/js/product.js{asset_v("assets/js/product.js")}"></script>'
    )
    return page_head('Product', 1,
                     'Client success software for agencies, consultancies and professional services: '
                     'one client memory, CARE scores and clear next actions.',
                     extra_head=prod_head) + body + page_foot()


def render_persona(slug: str) -> str:
    p = PERSONAS[slug]
    others = [(k, n) for k, n in PERSONA_LIST if k != slug][:3]
    h1_head, h1_hl, h1_tail = p['h1']

    # Hero quote card: optional circular headshot, the pull quote, attribution
    # block, and a "Read more" pill linking to the related customer story.
    _anon = anon_for(p['quote_name'], p['quote_pull'])
    photo_file = None if _anon else PEOPLE_PHOTOS.get(p['quote_name'])
    nudge_cls = ' is-nudge' if p.get('quote_nudge') else ''
    if _anon:
        photo_html = f'<div class="photo is-placeholder">{E(_anon[1])}</div>'
    elif photo_file:
        photo_html = (
            f'<img src="../../assets/img/people/{E(photo_file)}" alt="{E(p["quote_name"])}" '
            f'class="photo" loading="lazy">'
        )
    else:
        initials = ''.join(part[0] for part in p['quote_name'].split()[:2]).upper()
        photo_html = f'<div class="photo is-placeholder">{E(initials)}</div>'

    # Company logo in the quote attribution (falls back to the name when no logo
    # file exists) - hyperlinked when quote_co_url is set. Heights mirror the
    # home quote cards so every mark reads at a proportionate size.
    co_logo = {c['name']: c['file'] for c in CLIENT_LOGOS}
    co_logo['PASHN'] = co_logo['PASHN Media Agency']
    co_logo_h = {
        'Collective Content': 36, 'Tradedoubler': 32, 'NP Digital': 40, 'Verkeer': 40,
        'PASHN': 28, 'The Kite Factory': 64, 'Transmission': 32,
    }
    co_file = None if _anon else co_logo.get(p['quote_co'])
    # White-only logo files (made for dark backgrounds) are darkened to show on the white card.
    co_logo_dark = {'Collective Content'}
    co_cls = 'co-logo is-dark' if p['quote_co'] in co_logo_dark else 'co-logo'
    co_html = (f'<img class="{co_cls}" src="../../assets/img/clients/{E(co_file)}" '
               f'alt="{E(p["quote_co"])}" style="height:{co_logo_h.get(p["quote_co"], 36)}px">'
               if co_file else ('' if _anon else E(p['quote_co'])))
    if p.get('quote_co_url') and not _anon:
        co_html = f'<a href="{E(p["quote_co_url"])}">{co_html}</a>'

    # "Watch video" button: rendered only when a matching file exists at
    # assets/video/people/<name-slug>.{mp4,webm}. Opens in the shared lightbox
    # (kz-video-lightbox) wired up in assets/js/site.js.
    name_slug = p['quote_name'].lower().replace(' ', '-')
    video_html = ''
    for ext in (() if _anon else ('mp4', 'webm')):
        f = ROOT / 'assets' / 'video' / 'people' / f'{name_slug}.{ext}'
        if f.exists():
            video_src = f'../../assets/video/people/{name_slug}.{ext}'
            video_html = (
                f'<button class="watch-video" type="button" data-video-btn '
                f'data-video-src="{E(video_src)}">'
                f'<span class="play" aria-hidden="true"><svg width="9" height="10" viewBox="0 0 9 10" fill="currentColor" style="display:block"><path d="M0 0l9 5-9 5z"/></svg></span> Watch video'
                f'</button>'
            )
            break

    # "Why X love Kaizan" grid - 2 cols when 4 cards, 3 cols when 3 cards.
    love_cols_cls = ' cols-2' if len(p['love']) == 4 else ' cols-3'
    love_html = '\n'.join(
        f'''<div class="kz-love-cell">
          <div class="n">0{i+1}</div>
          <div class="t">{E(t)}</div>
          <div class="d">{E(d)}</div>
        </div>''' for i, (t, d) in enumerate(p['love'])
    )

    # Each product row optionally shows a looping asset from
    # assets/img/personas/<slug>/0N.{mp4,webm,gif,png,jpg}. Prefer video
    # (mp4 > webm) for smaller files; fall back to image; otherwise show
    # the diagonal-stripe placeholder.
    def _product_media(idx: int, name: str) -> str:
        base = ROOT / 'assets' / 'img' / 'personas' / slug
        stem = f'0{idx+1}'
        for ext in ('mp4', 'webm'):
            f = base / f'{stem}.{ext}'
            if f.exists():
                src = f'../../assets/img/personas/{slug}/{stem}.{ext}'
                return (f'<video class="frame-fill is-media" src="{E(src)}" '
                        f'autoplay muted loop playsinline preload="metadata" '
                        f'aria-label="{E(name)} product loop"></video>')
        for ext in ('gif', 'png', 'jpg', 'jpeg', 'webp'):
            f = base / f'{stem}.{ext}'
            if f.exists():
                src = f'../../assets/img/personas/{slug}/{stem}.{ext}'
                return (f'<img class="frame-fill is-media" src="{E(src)}" '
                        f'alt="{E(name)} product loop" loading="lazy">')
        return '<div class="frame-fill">GIF · product loop</div>'

    # "How Kaizan helps" - tabbed showcase: the features as a clickable list on
    # the left, one large media stage on the right that swaps to match.
    # Each feature has its own colour (number, card shadow, progress bar and
    # the stage's shadow); the first uses the brand yellow.
    # assets/js/persona.js auto-advances it (progress bar on the active item)
    # until the visitor clicks, then hands over control.
    _how_colors = ['var(--kz-yellow)', '#1FA591', '#7C5CFC', '#E8432B']
    how_tabs_html = '\n'.join(
        f"""<button class="kz-how-item{' is-active' if i == 0 else ''}" type="button" role="tab"
            id="how-tab-{i}" aria-controls="how-panel-{i}" aria-selected="{'true' if i == 0 else 'false'}"
            data-how-tab style="--accent:{_how_colors[i % 4]};">
          <span class="n">0{i+1}</span>
          <span class="body">
            <span class="t">{E(name)}</span>
            <span class="d-wrap"><span class="d">{E(desc)}</span></span>
          </span>
          <span class="kz-how-progress" aria-hidden="true"><span></span></span>
        </button>""" for i, (name, desc) in enumerate(p['products'])
    )
    how_panels_html = '\n'.join(
        f"""<div class="kz-how-panel{' is-active' if i == 0 else ''}" role="tabpanel" id="how-panel-{i}"
            aria-labelledby="how-tab-{i}" data-how-panel>
          {_product_media(i, name)}
        </div>""" for i, (name, desc) in enumerate(p['products'])
    )

    faqs_html = '\n'.join(
        f'''<details class="kz-faq-item">
          <summary>
            <h3>{E(qq)}</h3>
            <span class="ic" aria-hidden="true">+</span>
          </summary>
          <p>{E(aa)}</p>
        </details>''' for qq, aa in p['faqs']
    )

    others_html = '\n'.join(
        f'<a class="kz-persona-pill" href="../{k}/"><span>For {E(n)}</span><span class="arr">→</span></a>'
        for k, n in others
    )

    # H1: optional head, highlighted middle, optional tail.
    h1_parts = []
    if h1_head:
        h1_parts.append(f'{E(h1_head)} ')
    h1_parts.append(f'<span class="kz-mark">{E(h1_hl)}</span>')
    if h1_tail:
        h1_parts.append(E(h1_tail))
    h1_html = ''.join(h1_parts)

    body = f'''
    {nav_html(2)}

    <!-- HERO -->
    <section class="kz-persona-hero">
      <div class="kz-eyebrow">{E(p['eyebrow'])}</div>
      <div class="kz-persona-hero-grid">
        <div class="kz-persona-hero-text">
          <h1 class="kz-h1">{h1_html}</h1>
          <p class="kz-lede" style="margin-top:26px;max-width:560px;">{E(p['sub'])}</p>
          <div class="kz-flex" style="gap:10px;margin-top:28px;">
            <a class="kz-btn kz-btn-yellow" style="padding:14px 22px;" href="/demo/">Book a demo →</a>
            <a class="kz-btn kz-btn-ghost" style="padding:14px 22px;" href="../../resources/white-paper/">Download Client Service Benchmark 2026</a>
          </div>
        </div>
        <div class="kz-persona-quote{nudge_cls}">
          <div class="photo-wrap">{photo_html}</div>
          <div class="copy">
            <q>{E(p['quote_pull'])}</q>
            <div class="who">
              <div class="name">{E(_anon[0] + ', Agency Client ' + _anon[1] if _anon else p['quote_name'])}</div>
              {'' if _anon else '<div class="role">' + E(p['quote_role']) + '</div>'}
              <div class="co">{co_html}</div>
            </div>
          </div>
          <div class="actions-stack">
            {video_html}
            <a class="read-more" href="{E(p['quote_cta_href'] if p['quote_cta_href'].startswith(('http://','https://','mailto:')) else '../../' + p['quote_cta_href'])}"{(' target="_blank" rel="noopener"' if p['quote_cta_href'].startswith(('http://','https://')) else '')}>{E('Read the case study →' if _anon else p['quote_cta'])}</a>
          </div>
        </div>
      </div>
    </section>

    <!-- WHY {E(p['role_cap']).upper()} LOVE KAIZAN -->
    <section class="kz-section" id="persona-love">
      <div class="kz-eyebrow">Why {E(p['role'])} love Kaizan</div>
      <h2 class="kz-h2" style="margin:10px 0 28px;max-width:900px;">{E(p.get('love_h2') or f"The things {p['role_cap']} love.")}</h2>
      <div class="kz-love-grid{love_cols_cls}" data-swipe-row>{love_html}</div>
    </section>

    <!-- HOW KAIZAN HELPS -->
    <section class="kz-section" id="persona-how">
      <div class="kz-eyebrow">How Kaizan helps</div>
      <h2 class="kz-h2" style="margin:12px 0 36px;max-width:900px;">{E(p['product_h2'])}</h2>
      <div class="kz-how" data-how>
        <div class="kz-how-list" role="tablist" aria-label="How Kaizan helps">
          {how_tabs_html}
        </div>
        <div class="kz-how-stage" data-how-stage>
          {how_panels_html}
        </div>
      </div>
    </section>

    <!-- FAQs -->
    <section class="kz-section" id="persona-faqs">
      <div class="kz-eyebrow">FAQs</div>
      <h2 class="kz-h2" style="margin-top:10px;margin-bottom:32px;">
        {E(p.get('faq_h2') or f"The questions {p['role']} ask us.")}
      </h2>
      <div class="kz-persona-faqs">{faqs_html}</div>
    </section>

    <!-- NOT QUITE YOU? -->
    <section class="kz-persona-ribbon">
      <div class="kz-eyebrow">Not quite you?</div>
      <div class="kz-persona-ribbon-grid">{others_html}</div>
    </section>

    <!-- CTA -->
    <section class="kz-cta-band-dark">
      <h2 class="head">{E(p['cta'])}</h2>
      <div class="actions">
        <a class="kz-btn kz-btn-yellow" style="padding:14px 24px;font-size:15px;" href="/demo/">Book a demo</a>
        <a class="kz-btn kz-btn-ghost-light" style="padding:14px 24px;font-size:15px;" href="../../about/">Talk to our CEO</a>
      </div>
    </section>

    {footer_html(2)}
    '''
    label = next((n for k, n in PERSONA_LIST if k == slug), slug.replace('-', ' ').title())
    title = p.get('meta_title') or f'For {label}'
    desc = p.get('meta_description') or p['sub']
    extra = (f'<link rel="stylesheet" href="../../assets/css/persona.css'
             f'{asset_v("assets/css/persona.css")}">'
             f'<script defer src="../../assets/js/persona.js{asset_v("assets/js/persona.js")}"></script>')
    if p.get('schema'):
        extra += ld_script([
            ld_webpage(title, desc, dateModified=None),
            {'@type': 'FAQPage', '@id': LD_PAGE + '#faq', 'mainEntity': ld_faq_entities(p['faqs'])},
        ])
    return page_head(title, 2, desc, extra_head=extra) + body + page_foot()


def render_customers() -> str:
    cases = [
        ('Anything Is Possible','Media agency · 80 people','3.2h saved / AM / week','warm',
         'Kaizan is the account manager who never sleeps.','Mark Raymond','Co-founder', 'anything-is-possible'),
        ('Verkeer','Dutch agency · 40 people','2× QBR prep','olive',
         'We cut account review prep from 6 hours to 40 minutes.','Hannah Carthy','MD', 'verkeer'),
        ('The Kite Factory','Media · 120 people','3 saves / quarter','sand',
         'Three client saves this quarter we would have missed.','Gabriella Krite','Head of Operations', 'the-kite-factory'),
        ('Scale Digital','Consulting · 200 people','2.1× upsell','warm',
         'Expansion signals we used to miss now hit our desk the same day.','Stephen Kerin','Director', 'scale'),
    ]

    stats_html = '\n'.join(
        f'<div class="kz-stat-cell"><div class="num">{E(n)}</div><div class="lbl">{E(l)}</div></div>'
        for n, l in [('60+','client-services teams'),
                     ('3.2h','saved per AM / week'), ('9 / 10','would recommend')]
    )

    feat = cases[0]
    feat_panel_stats = '\n'.join(
        f'<div><div class="v">{E(n)}</div><div class="l">{E(l.upper())}</div></div>'
        for n, l in [('3.2h','saved / AM / week'), ('12','quarters running')]
    )

    other_cards = '\n'.join(
        f'''<a class="kz-case-card" href="{slug}/">
          <div class="top">
            <div class="name">{E(co)}</div>
            <div class="metric">{E(metric)}</div>
          </div>
          <div class="kind">{E(kind)}</div>
          <q>{E(q)}</q>
          <div class="foot">
            {portrait(name, role, tone=tone, size='xs', depth=1, named=True)}
            <span class="read">Read case study →</span>
          </div>
        </a>''' for co, kind, metric, tone, q, name, role, slug in cases[1:]
    )

    body = f'''
    {nav_html(1, active='Case studies')}

    <!-- HERO -->
    <section class="kz-section-tight">
      <div class="kz-eyebrow">Case studies · 60+ client-services teams</div>
      <h1 class="kz-h1" style="margin:20px 0 0;max-width:1100px;font-size:clamp(40px,4.8vw,66px);line-height:1.02;">
        The teams running Kaizan keep their clients
        <span class="kz-mark">and grow them.</span>
      </h1>
    </section>

    <!-- STATS -->
    <section class="kz-stat-row">{stats_html}</section>

    <!-- FEATURED -->
    <section class="kz-featured-case">
      <div class="panel">
        <div class="kz-eyebrow" style="color:rgba(255,251,240,.6);">Featured case · Anything Is Possible</div>
        <q>{E(feat[4])}</q>
        <div class="stats">{feat_panel_stats}</div>
        <a class="read" href="#">Read the case study →</a>
      </div>
      {portrait('Mark Raymond', 'Co-founder · AIP', tone='warm', size='2xl', layout='stacked', depth=1, named=True)}
    </section>

    <!-- MORE STORIES -->
    <section class="kz-case-cards">
      <h2 class="kz-h2" style="margin-bottom:24px;">More stories.</h2>
      <div class="kz-case-grid">{other_cards}</div>
    </section>

    <!-- CTA -->
    <section class="kz-cta-band kz-cta-band-sm">
      <h2 class="head">Be the next case study.</h2>
      <div class="actions">
        <a class="kz-btn kz-btn-black" style="padding:14px 24px;" href="/demo/">Book a demo</a>
      </div>
    </section>

    {footer_html(1)}
    '''
    return page_head('Case Studies', 1,
                     '60+ client-services teams running Kaizan to keep their clients and grow them.') + body + page_foot()


def render_case_study(slug: str) -> str:
    c = CASE_DATA[slug]
    stats_html = '\n'.join(
        f'<div class="kz-stat-cell"><div class="num">{E(n)}</div><div class="lbl">{E(l)}</div></div>'
        for n, l in c['stats']
    )
    body_html = '\n'.join(
        f'<section><h2 class="kz-h2">{E(h)}.</h2><p>{E(p)}</p></section>'
        for h, p in c['body']
    )

    body = f'''
    {nav_html(2, active='Case studies')}

    <!-- BREADCRUMB -->
    <section class="kz-case-crumb">
      <a href="../">← Case studies</a><span class="sep">/</span><span>{E(c['co'])}</span>
    </section>

    <!-- HERO -->
    <section class="kz-case-hero">
      <div>
        <div class="kz-eyebrow">Case study · {E(c['kind'])}</div>
        <div class="name">{E(c['co'])}</div>
        <h1 class="head">{E(c['headline'])}</h1>
        <div class="metric">{E(c['metric'].upper())}</div>
      </div>
      {portrait(c['name'], f"{c['role']} · {c['co']}", tone=c['tone'], size='2xl', layout='stacked', depth=2, named=True)}
    </section>

    <!-- STATS -->
    <section class="kz-stat-row">{stats_html}</section>

    <!-- BODY -->
    <section class="kz-case-body">
      <div class="pull">
        <q>{E(c['quote'])}</q>
        <div class="kz-mt-md">{portrait(c['name'], f"{c['role']} · {c['co']}", tone=c['tone'], size='sm', depth=2, named=True)}</div>
      </div>
      <div class="sections">{body_html}</div>
    </section>

    <!-- CTA -->
    <section class="kz-cta-band">
      <h2 class="head" style="font-size:48px;max-width:780px;margin:0 auto;">
        Want this kind of story for your firm?
      </h2>
      <div class="actions">
        <a class="kz-btn kz-btn-black" style="padding:14px 24px;" href="/demo/">Book a demo</a>
        <a class="kz-btn kz-btn-ghost" style="padding:14px 24px;background:transparent;" href="../">Read more stories</a>
      </div>
    </section>

    {footer_html(2)}
    '''
    return page_head(f'{c["co"]} · Case study', 2,
                     f'{c["headline"]} A {c["co"]} case study from Kaizan.') + body + page_foot()


def render_insights() -> str:
    posts = INSIGHTS_POSTS
    feat = posts[0]
    side_html = '\n'.join(
        f'''<a class="kz-insights-side-card" href="#">
          <div class="cover" style="background-image:url(\'{E(p["img"])}\');"></div>
          <div class="body">
            <span class="kz-eyebrow">{E(p["cat"])}</span>
            <div class="kz-h3" style="font-size:18px;">{E(p["t"])}</div>
            <div class="meta">{E(p["date"].upper())} · {E(p["meta"].upper())}</div>
          </div>
        </a>''' for p in posts[1:3]
    )
    cards_html = '\n'.join(
        f'''<a class="kz-insights-card" href="#">
          <div class="cover" style="background-image:url(\'{E(p["img"])}\');"></div>
          <div class="body">
            <span class="kz-eyebrow">{E(p["cat"])}</span>
            <h3 class="title">{E(p["t"])}</h3>
            <p class="excerpt">{E(p["d"])}</p>
            <div class="meta">{E(p["author"].upper())} · {E(p["date"].upper())} · {E(p["meta"].upper())}</div>
          </div>
        </a>''' for p in posts
    )

    body = f'''
    {nav_html(1, active='Resources')}

    <section class="kz-insights-hero">
      <div class="kz-eyebrow">Blog · from the Kaizan team</div>
      <h1 class="kz-h1 kz-h1-xl" style="margin:20px 0 0;max-width:1100px;">
        Notes on building <span class="kz-mark kz-mark-tight">Client Super Intelligence.</span>
      </h1>
      <p class="kz-lede" style="margin-top:22px;max-width:680px;">
        Product updates, field notes from the firms running Kaizan, and the occasional strong opinion from the team.
      </p>
    </section>

    <section class="kz-insights-featured">
      <article class="kz-insights-feat-main">
        <div class="cover" style="background-image:url('{E(feat['img'])}');"></div>
        <div class="body">
          <div class="kz-flex" style="gap:14px;">
            <span class="kz-eyebrow">{E(feat['cat'])}</span>
            <span class="kz-eyebrow">FEATURED</span>
          </div>
          <h2 class="title">{E(feat['t'])}</h2>
          <p class="excerpt">{E(feat['d'])}</p>
          <div class="foot">
            <span class="meta">{E(feat['date'])} · {E(feat['meta'])}</span>
            <a class="read" href="#">Read post →</a>
          </div>
        </div>
      </article>
      <div class="kz-insights-feat-side">{side_html}</div>
    </section>

    <section class="kz-insights-grid">
      <div class="head">
        <h2 class="title">Latest posts</h2>
        <a href="#" style="font-size:13px;font-weight:600;color:var(--kz-mute);text-decoration:none;">Sort · Newest ↓</a>
      </div>
      <div class="kz-insights-cards">{cards_html}</div>
    </section>

    {footer_html(1)}
    '''
    return page_head('Blog', 1,
                     'Notes on building client super intelligence: POV, product updates, field notes and benchmarks.') + body + page_foot()


def cover_src(post: dict, depth: int) -> str:
    """Cover image src for a post page at the given depth: the colocated asset if
    present (assets/img/blog/<slug>/...), else a generated gradient fallback."""
    if post.get('cover_asset'):
        rel = 'assets/img/' + post['cover_asset']
        return relpath(depth) + rel + asset_v(rel)
    glyph = (post.get('title') or 'KZ').strip()[:2].upper() or 'KZ'
    return cover('#FFB900', '#FFD86B', glyph)


def og_tags(post: dict) -> str:
    """OpenGraph/Twitter/canonical <head> tags for a blog post (depth 3).
    `canonical` frontmatter (set on Medium imports) wins; else self-canonical."""
    url = f"https://kaizan.ai/blog/{post['topic']}/{post['slug']}/"
    img = f"https://kaizan.ai/assets/img/{post['cover_asset']}" if post.get('cover_asset') else ''
    canon = post.get('canonical') or url
    t = [
        f'<link rel="canonical" href="{E(canon)}">',
        '<meta property="og:type" content="article">',
        f'<meta property="og:title" content="{E(post["title"])}">',
        f'<meta property="og:description" content="{E(post.get("meta_description") or post.get("excerpt", ""))}">',
        f'<meta property="og:url" content="{E(url)}">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{E(post["title"])}">',
        f'<meta name="twitter:description" content="{E(post.get("meta_description") or post.get("excerpt", ""))}">',
    ]
    if img:
        t.append(f'<meta property="og:image" content="{E(img)}">')
        t.append(f'<meta name="twitter:image" content="{E(img)}">')
    t += ['<meta property="og:site_name" content="Kaizan">',
          '<meta property="og:locale" content="en_GB">',
          '<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1">',
          f'<meta name="author" content="{E(post.get("meta_author") or "James Caples")}">']
    if post.get('keywords'):
        t.append(f'<meta name="keywords" content="{E(", ".join(str(k) for k in post["keywords"]))}">')
        t += [f'<meta property="article:tag" content="{E(str(k))}">' for k in post['keywords'][:6]]
    t.append(f'<meta property="article:section" content="{E(blog.TOPICS.get(post["topic"], ("",))[0])}">')
    if img:
        alt = E(post.get('cover_alt') or post['title'])
        t += [f'<meta property="og:image:alt" content="{alt}">', f'<meta name="twitter:image:alt" content="{alt}">']
    return '\n        '.join(t)


def resources_head(depth: int) -> str:
    """Stylesheet shared by the Resources pages (blog, Knowledge Hub, FAQs,
    Security): restyles them in the product-page visual language, yellow-led."""
    return (f'<link rel="stylesheet" href="{relpath(depth)}assets/css/resources.css'
            f'{asset_v("assets/css/resources.css")}">')


def _blog_cards(posts: list, depth: int) -> str:
    """Card grid for a list of posts, linking to /blog/<topic>/<slug>/ from a page at `depth`."""
    pre = '../' * (depth - 1)
    cards = '\n'.join(
        f'''<a class="kz-insights-card{' is-featured' if p.get('layout') == 'feature' else ''}" href="{pre}{E(p["topic"])}/{E(p["slug"])}/">
              {'<span class="kz-card-sticker">Featured</span>' if p.get('layout') == 'feature' else ''}
              <div class="cover" style="background-image:url('{cover_src(p, depth)}');"></div>
              <div class="body">
                <h3 class="title">{E(p["title"])}</h3>
                <p class="excerpt">{E(p["excerpt"])}</p>
                <div class="meta">{E(blog.TOPICS.get(p["topic"], ("",))[0].upper())} · {E(p["date"].upper())}</div>
              </div>
            </a>''' for p in posts)
    return f'<section class="kz-insights-grid"><div class="kz-insights-cards">{cards}</div></section>'


def _blog_topic_nav(depth: int, active: str = '') -> str:
    """Row of topic links shown under the hero of /blog/ and each /blog/<topic>/ page."""
    pre = '../' * (depth - 1)
    def chip(href, label, on):
        style = ('background:#FFB900;color:#111;' if on else 'border:1px solid rgba(0,0,0,.18);color:inherit;')
        return (f'<a href="{href}" style="display:inline-block;padding:7px 14px;border-radius:999px;'
                f'font-size:13px;font-weight:600;text-decoration:none;{style}">{E(label)}</a>')
    chips = [chip(pre or './', 'All posts', not active)]
    chips += [chip(f'{pre}{t}/', label, t == active) for t, (label, _d) in blog.TOPICS.items()]
    return ('<nav aria-label="Blog topics" style="display:flex;flex-wrap:wrap;gap:10px;'
            'padding:0 var(--kz-gutter,24px) 28px;">' + ''.join(chips) + '</nav>')


def render_blog_index(posts: list) -> str:
    """The public /blog/ landing - a card grid of all published posts (depth 1)."""
    if posts:
        grid = _blog_cards(posts, 1)
    else:
        grid = '''<section class="kz-blog-empty">
          <div class="head">No posts yet.</div>
          <p>Add a post at <code>content/blog/&lt;slug&gt;/index.md</code> and re-run
          <code>python3 tools/build.py</code>. See <code>content/blog/AUTHORING.md</code>.</p>
        </section>'''

    body = f'''
    {nav_html(1, active='Blog')}
    <section class="kz-insights-hero">
      <div class="kz-eyebrow">Blog · from the Kaizan team</div>
      <h1 class="kz-h1 kz-h1-xl" style="margin:20px 0 0;max-width:1100px;">
        Client Service <span class="kz-mark kz-mark-tight">Super Intelligence</span>
      </h1>
      <p class="kz-lede" style="margin-top:22px;max-width:680px;">
        How the best client teams win, keep and grow the relationships that matter.
      </p>
    </section>
    {_blog_topic_nav(1)}
    {grid}
    {footer_html(1)}
    {_wp_popup_html()}
    '''
    # The blog landing page is indexable and listed in the sitemap (it is the hub for every post).
    return page_head('Blog', 1,
                     'Field notes, product updates and research on client relationships from the '
                     'Kaizan team.',
                     extra_head=resources_head(1)) + body + page_foot()


def render_blog_topic(topic: str, posts: list) -> str:
    """A topic landing page, /blog/<topic>/ (depth 2): the posts filed under one topic."""
    label, desc = blog.TOPICS[topic]
    body = f'''
    {nav_html(2, active='Blog')}
    <section class="kz-insights-hero">
      <div class="kz-eyebrow">Blog · {E(label)}</div>
      <h1 class="kz-h1 kz-h1-xl" style="margin:20px 0 0;max-width:1100px;">{E(label)}</h1>
      <p class="kz-lede" style="margin-top:22px;max-width:680px;">{E(desc)}</p>
    </section>
    {_blog_topic_nav(2, topic)}
    {_blog_cards(posts, 2)}
    {footer_html(2)}
    {_wp_popup_html()}
    '''
    return page_head(f'{label} | Blog', 2, desc, extra_head=resources_head(2)) + body + page_foot()


def render_blog_feature(post: dict) -> str:
    """A "feature" post (frontmatter `layout: feature`): a full-screen film-still hero with the
    title, a long-read body with numbered sections and pull quotes, and the section headed
    `closing` set as a closing panel with the booking call to action."""
    p, slug = relpath(3), post['slug']
    hero_rel = f"assets/img/blog/{slug}/{post['hero']}"
    body = post.get('body', '')
    closing = ''
    if post.get('closing'):
        m = re.search(r'<h2[^>]*>\s*' + re.escape(E(post['closing']).replace('&#x27;', "'")) + r'\s*</h2>(.*?)(?=<h2[ >]|$)',
                      body, re.S)
        if m:
            body = body[:m.start()] + body[m.end():]
            closing = f'''
        <section class="kz-feat-close">
          <h2>{E(post['closing'])}</h2>
          {m.group(1).strip()}
          <div class="kz-feat-close-cta">
            <a class="kz-feat-btn kz-feat-btn-primary" href="{p}demo/">Book a demo</a>
            <a class="kz-feat-btn" href="{p}product/">Explore the software</a>
          </div>
        </section>'''
    secs = re.split(r'(?=<h2[ >])', body)
    for i in range(2, len(secs), 2):
        sec, tail = secs[i], ''
        m = re.search(r'\s*(<figure class="kz-post-video.*?</figure>)\s*$', sec, re.S)
        if m:
            sec, tail = sec[:m.start()], m.group(1)
        secs[i] = f'<section class="kz-feat-band">{sec.strip()}</section>\n{tail}'
    body = ''.join(secs)
    film = re.search(r'<figure class="kz-post-video kz-film" id="([^"]+)"', body)
    minutes = max(1, round(post.get('words', 0) / 230))
    meta = [E(post.get('date', '')), f'{minutes} min read'] + (['Includes a film (just over two minutes)'] if film else [])
    watch = (f'<a class="kz-feat-watch" href="#{film.group(1)}"><span class="kz-feat-watch-ic" aria-hidden="true"></span>'
             'Watch the film</a>') if film else ''
    label = blog.TOPICS.get(post['topic'], ('',))[0]
    # `signoff: Name | Title` -> the author's sign-off under the essay.
    who = [x.strip() for x in post.get('signoff', '').split('|') if x.strip()]
    photo = ''
    if post.get('signoff_photo'):  # `signoff_photo: glen.jpg` in the post folder -> a round headshot
        rel = f"assets/img/blog/{slug}/{post['signoff_photo']}"
        photo = f'<img class="kz-feat-signoff-photo" src="{p}{rel}{asset_v(rel)}" alt="{E(who[0]) if who else ""}" width="64" height="64">'
    signoff = (f'<div class="kz-feat-signoff">{photo}<div class="kz-feat-signoff-txt"><strong>{E(who[0])}</strong>'
               + ''.join(f'<span>{E(x)}</span>' for x in who[1:]) + '</div></div>') if who else ''
    # Without a closing panel, the essay still ends on the booking buttons.
    cta = (f'<div class="kz-feat-close-cta kz-feat-end-cta">'
           f'<a class="kz-feat-btn kz-feat-btn-primary" href="{p}demo/">Book a demo</a>'
           f'<a class="kz-feat-btn" href="{p}product/">Explore the software</a></div>')
    page = f'''
    {nav_html(3, active='Blog')}
    <article class="kz-post kz-feature">
      <header class="kz-feat-hero">
        <img class="kz-feat-hero-img" src="{p}{hero_rel}{asset_v(hero_rel)}" alt="{E(post.get('hero_alt', ''))}" fetchpriority="high" decoding="async">
        <div class="kz-feat-hero-in">
          <h1 class="kz-feat-title">{E(post['title'])}</h1>
          {watch}
          {f'<p class="kz-feat-dek">{E(post["dek"])}</p>' if post.get('dek') else ''}
          <div class="kz-feat-meta">{''.join(f'<span>{x}</span>' for x in meta)}</div>
        </div>
      </header>
      <div class="kz-essay-body kz-post-body kz-feat-body">
        {body}
        {signoff}
        {closing or cta}
        <div class="kz-post-back"><a href="../">← More in {E(label)}</a> · <a href="../../">All posts</a></div>
      </div>
    </article>
    {footer_html(3)}
    '''
    extra = og_tags(post)
    if post.get('schema'):
        extra += '\n        ' + ld_script([ld_blogposting(post), ld_author_person()])
    extra += f'\n        <script defer src="{p}assets/js/blog-post.js{asset_v("assets/js/blog-post.js")}"></script>'
    # feature.css after resources.css, so it wins over the standard post styles.
    extra += ('\n        ' + resources_head(3) +
              f'\n        <link rel="stylesheet" href="{p}assets/css/feature.css{asset_v("assets/css/feature.css")}">')
    return page_head(post.get('meta_title') or post['title'], 3,
                     post.get('meta_description') or post.get('excerpt', ''),
                     extra_head=extra) + page + page_foot()


def post_body_with_anchors(body: str) -> str:
    """Gives every H2/H3 in a post an anchor id (for jump links) and, on long posts (6+ H2s) that
    don't already open with an "In this guide/post" line, inserts an "In this post" jump list
    before the first H2."""
    import html as _h
    used, h2s = set(), []

    def slug(text):
        base = re.sub(r'[^a-z0-9]+', '-', _h.unescape(re.sub(r'<[^>]+>', '', text)).lower()).strip('-')[:60] or 'section'
        out, n = base, 2
        while out in used:
            out, n = f'{base}-{n}', n + 1
        used.add(out)
        return out

    def add_id(m):
        tag, attrs, inner = m.group(1), m.group(2), m.group(3)
        idm = re.search(r'\bid="([^"]+)"', attrs)
        if idm:
            used.add(idm.group(1)); sid = idm.group(1)
        else:
            sid = slug(inner); attrs += f' id="{sid}"'
        if tag == 'h2':
            h2s.append((sid, inner))
        return f'<{tag}{attrs}>{inner}</{tag}>'

    out = re.sub(r'<(h[23])\b([^>]*)>(.*?)</\1>', add_id, body, flags=re.S)
    if len(h2s) >= 4 and not re.search(r'In this (guide|post)', out):
        items = ''.join(f'<li><a href="#{sid}">{title_case_heading_text(inner)}</a></li>' for sid, inner in h2s)
        toc = f'<nav class="kz-toc" aria-label="In this post"><p class="kz-toc-title">In this post</p><ol>{items}</ol></nav>'
        out = out.replace('<h2', toc + '<h2', 1) if '<h2' in out else out
    return out


def render_blog_post(post: dict) -> str:
    """Render a single blog post page at /blog/<topic>/<slug>/index.html (depth 3)."""
    if post.get('layout') == 'feature':
        return render_blog_feature(post)
    hero_size = blog._img_size(ROOT / 'assets' / 'img' / post['cover_asset']) if post.get('cover_asset') else None
    hero_dims = f' width="{hero_size[0]}" height="{hero_size[1]}"' if hero_size else ''
    hero = (f'<img class="kz-post-hero" src="{cover_src(post, 3)}"{hero_dims} '
            f'alt="{E(post.get("cover_alt") or post["title"])}" decoding="async" fetchpriority="high">') if post.get('cover_asset') else ''
    if hero:
        # The cover's text version, unless the same graphic also appears in the body (it gets one there).
        cover_name = post['cover_asset'].rsplit('/', 1)[-1]
        if f'/{cover_name}' not in post.get('body', ''):
            hero += blog.image_text_html(post['slug'], cover_name)
    label = blog.TOPICS.get(post['topic'], ('',))[0]
    # No visible publish/update dates, and none in meta or schema.
    parts = []
    if post.get('youtube'):
        parts.append('<a class="kz-post-watch-link" href="#watch">Watch the video</a>')
    byline = f'<p class="kz-post-byline">{" · ".join(parts)}</p>' if parts else ''
    body = f'''
    {nav_html(3, active='Blog')}
    <article class="kz-essay kz-post" style="padding-top:48px;">
      <div class="kz-essay-body kz-post-body">
        <h1 class="kz-post-title">{E(post['title'])}</h1>
        {byline}
        {hero}
        {recording_btn(post)}
        {youtube_embed(post)}
        {post_body_with_anchors(post.get('body', '<p>(empty)</p>'))}
        <div class="kz-post-back"><a href="../">← More in {E(label)}</a> · <a href="../../">All posts</a></div>
      </div>
    </article>
    {footer_html(3)}
    {_wp_popup_html()}
    '''
    extra = og_tags(post)
    if post.get('cover_asset'):
        # The cover is the LCP element: start fetching it before the body is parsed.
        extra += f'\n        <link rel="preload" as="image" href="{cover_src(post, 3)}" fetchpriority="high">'
    if post.get('schema') and post.get('schema_nodes'):
        extra += '\n        ' + ld_script(blog_extra_ld(post, blog_schema_nodes(post)))
    elif post.get('schema'):
        extra += '\n        ' + ld_script(blog_extra_ld(post, [ld_blogposting(post), ld_author_person()]))
    if 'data-flow' in post.get('body', '') or 'kz-film' in post.get('body', ''):
        extra += (f'\n        <script defer src="{relpath(3)}assets/js/blog-post.js'
                  f'{asset_v("assets/js/blog-post.js")}"></script>')
    # Keep the whole <title> within 60 characters: drop the " · Kaizan" suffix when it would overflow.
    page_title = post.get('meta_title') or post['title']
    return page_head(page_title, 3,
                     post.get('meta_description') or post.get('excerpt', ''),
                     extra_head=extra + '\n        ' + resources_head(3),
                     brand=post.get('brand', True) and len(page_title) + len(' · Kaizan') <= 60) + body + page_foot()


RESOURCES_HUB = [
    ('The Client Service Benchmark 2026', 'resources/white-paper/', '#FFB900', '#FFD86B', 'WP',
     'Client Service Benchmark 2026', 'The Best vs The Rest: what separates the client service teams that keep and grow clients.'),
    ('The Client Health Playbook', 'resources/client-health-playbook/', '#FFD86B', '#FFB900', 'CH',
     'Playbook', 'See client risk before it is too late: the habits of the best client teams, the CARE framework and a plan you can start today.'),
    ('The accounts that cut weren\u2019t single-threaded', 'resources/contact-spread-before-cuts/', '#FFB900', '#FFD86B', 'DP',
     'Data paper', 'What 302 agency client accounts did before they cut back or grew: nine findings, the caveats and a 30-day plan.'),
    ('Blog', 'blog/', '#FFD86B', '#FFE9A8', 'Bl',
     'Blog', 'Field notes, playbooks and product updates for client service and account teams.'),
    ('Videos', 'videos/', '#FFD86B', '#FFE9A8', 'Vi',
     'Videos', 'Short videos on client management, retention, QBRs, onboarding and churn prediction, each with its full guide.'),
    ('Case studies', 'case-studies/', '#FFB900', '#FFC933', 'Cs',
     'Case studies', 'How agencies and service firms use Kaizan to protect and grow client relationships.'),
    ('Knowledge Hub', 'knowledge-hub/', '#FFD86B', '#FFB900', 'KH',
     'Knowledge Hub', 'Answers to the questions client success and account managers search for most.'),
    ('Hall of Fame', 'hall-of-fame/', '#FFB900', '#FFD86B', 'HF',
     'Hall of Fame', 'Recognising the people and teams setting the standard in client service.'),
    ('FAQs', 'faq/', '#FFD86B', '#FFE9A8', 'FAQ',
     'FAQs', 'Common questions about Kaizan, how it works and how to get started.'),
    ('Security', 'security/', '#FFB900', '#FFC933', 'Sec',
     'Trust and security', 'How Kaizan protects your client data.'),
]


def render_videos(posts: list) -> str:
    """/videos/ (depth 1): every post that has a YouTube video, with its thumbnail and a link to the guide."""
    vids = sorted((x for x in posts if x.get('youtube')), key=lambda x: x['title'])
    cards = '\n'.join(
        f'''<a class="kz-insights-card" href="{relpath(1)}blog/{E(x['topic'])}/{E(x['slug'])}/">
              <div class="cover" style="background-image:url('https://i.ytimg.com/vi/{E(x['youtube'])}/hqdefault.jpg');background-size:cover;background-position:center;"></div>
              <div class="body">
                <h3 class="title">{E(x.get('video_title') or x['title'])}</h3>
                <p class="excerpt">{E(x.get('excerpt', ''))}</p>
                <div class="meta">WATCH AND READ THE GUIDE</div>
              </div>
            </a>''' for x in vids)
    body = f'''
    {nav_html(1, active='Resources')}
    <section class="kz-insights-hero">
      <div class="kz-eyebrow">Videos · from the Kaizan team</div>
      <h1 class="kz-h1 kz-h1-xl" style="margin:20px 0 0;max-width:1100px;">
        Short videos on <span class="kz-mark kz-mark-tight">client success</span> software
      </h1>
      <p class="kz-lede" style="margin-top:22px;max-width:680px;">
        Each video sits at the top of the guide it summarises. Pick one to watch it and read the full post.
      </p>
    </section>
    <section class="kz-insights-grid"><div class="kz-insights-cards">{cards}</div></section>
    {footer_html(1)}
    {_wp_popup_html()}
    '''
    return page_head('Videos', 1,
                     'Short videos on client management, retention, QBRs, onboarding and churn prediction, '
                     'each with its full guide.', extra_head=resources_head(1)) + body + page_foot()


def render_resources() -> str:
    """The /resources/ hub (depth 1): one card per resource section of the site."""
    cards = '\n'.join(
        f'''<a class="kz-insights-card" href="{relpath(1)}{E(href)}">
              <div class="cover" style="background-image:url('{cover(a, b, g)}');"></div>
              <div class="body">
                <h3 class="title">{E(title)}</h3>
                <p class="excerpt">{E(desc)}</p>
                <div class="meta">{E(tag.upper())}</div>
              </div>
            </a>''' for title, href, a, b, g, tag, desc in RESOURCES_HUB)
    body = f'''
    {nav_html(1, active='Resources')}
    <section class="kz-insights-hero">
      <div class="kz-eyebrow">Resources · from the Kaizan team</div>
      <h1 class="kz-h1 kz-h1-xl" style="margin:20px 0 0;max-width:1100px;">
        Resources for <span class="kz-mark kz-mark-tight">client service</span> teams
      </h1>
      <p class="kz-lede" style="margin-top:22px;max-width:680px;">
        Research, playbooks, customer stories and answers: everything we have published on keeping and growing client relationships.
      </p>
    </section>
    <section class="kz-insights-grid"><div class="kz-insights-cards">{cards}</div></section>
    {footer_html(1)}
    {_wp_popup_html()}
    '''
    return page_head('Resources', 1,
                     'Research, playbooks, case studies and answers on client relationships, '
                     'from the team behind Kaizan.',
                     extra_head=resources_head(1)) + body + page_foot()


# Mailchimp signup form for the Client Health Playbook. UK values from the Mailchimp embed; the
# US form id and tag are swapped in by build_us_locale().
PB_MC = dict(u='b61e5cb1cebf0c30b44ebb455', id='1ea9163949', f_id='0039efe5f0', tags='3789801,3789536')
PB_MC_US = dict(f_id='0038efe5f0', tags='3789802,3789550')  # US signup form id + tag (from the US Mailchimp embed)
PB_UTM = [('UTMSRC', 'utm_source'), ('UTMMED', 'utm_medium'), ('UTMTRM', 'utm_term'), ('UTMQRPLC', 'qr_placement'),
          ('UTMCTA', 'utm_cta'), ('UTMCAMP', 'utm_campaign'), ('UTMCONT', 'utm_content'),
          ('UTMCOUNTRY', 'utm_country'), ('UTMUSP', 'utm_usp'), ('UTMANGL', 'utm_angle'),
          ('UTMHOOK', 'utm_hook'), ('GCLID', 'gclid'), ('UTMID', 'utm_id'), ('UTMADGRP', 'utm_adgroup')]


def render_client_health_playbook() -> str:
    """/resources/client-health-playbook/ (depth 2): gated landing page for The Client Health
    Playbook. Styles in assets/css/playbook.css, form in assets/js/playbook.js. Source copy is
    UK English; the /us/ mirror is respelt automatically by build_us_locale()."""
    roles = ['Head of Client Services / CS', 'Account Director / Manager', 'Agency Leader',
             'Founder / CEO', 'C-level (COO, CFO, CRO)', 'Head of AI / CTO', 'Other']
    options = '\n'.join(f'<option>{E(r)}</option>' for r in roles)
    css = f'<link rel="stylesheet" href="{relpath(2)}assets/css/playbook.css{asset_v("assets/css/playbook.css")}">'
    js = f'<script defer src="{relpath(2)}assets/js/playbook.js{asset_v("assets/js/playbook.js")}"></script>'

    def point(colour, text):
        return f'<li><i style="background:{colour}"></i><span>{text}</span></li>'

    def number(colour, big, text, note):
        return (f'<div class="pb-num" style="background:{colour}"><b>{big}</b>'
                f'<div><strong>{text}</strong><span>{note}</span></div></div>')

    mc_q = f"?u={PB_MC['u']}&id={PB_MC['id']}&f_id={PB_MC['f_id']}"
    mc_post = 'https://kaizan.us6.list-manage.com/subscribe/post' + mc_q.replace('&', '&amp;')
    mc_json = 'https://kaizan.us6.list-manage.com/subscribe/post-json' + mc_q.replace('&', '&amp;')
    utm_inputs = ''.join(f'<input type="hidden" name="{n}" data-utm="{k}" value="">' for n, k in PB_UTM)

    habits = [
        ('#FFB900', 'Centralise every channel into one view', 'The goal is a view of the account, not an archive.'),
        ('#06D6A0', 'Standardise the process across every team', 'Standardise the judgement, not just the report.'),
        ('#4CC9F0', 'Reinvest time saved on admin into watching', 'Point the freed time at early signals: reduced engagement, vaguer feedback.'),
        ('#FF6B6B', 'Watch for underlying sentiment, not status', 'A polite or collaborative tone is not the same as a safe one.'),
        ('#B388FF', 'Make &ldquo;at risk&rdquo; a shared definition, not tribal knowledge', 'Write it down on one page the whole team can act on.'),
    ]
    habits_html = '\n'.join(
        f'<div class="pb-habit"><b style="background:{c}">{i}</b><div><strong>{t}</strong><span>{d}</span></div></div>'
        for i, (c, t, d) in enumerate(habits, 1))

    pillars = [
        ('#B388FF', 'C', 'Client Satisfaction', '41 vs 14', 'CSAT checks a year, top against bottom accounts'),
        ('#4CC9F0', 'A', 'Activity with Stakeholders', '1.67 vs 0.92', 'decision-maker calls a month, top against bottom'),
        ('#FF6B6B', 'R', 'Relationship Strength', '15.3 vs 6.9', 'risks surfaced a year, top against bottom accounts'),
        ('#06D6A0', 'E', 'Expansion Opportunities', 'Built on the rest', 'expansion depends on the other three pillars being healthy'),
    ]
    pillars_html = '\n'.join(
        f'<div class="pb-pillar" style="background:{c}"><div><b>{l}</b><strong>{n}</strong></div>'
        f'<div><em>{big}</em><span>{d}</span></div></div>' for c, l, n, big, d in pillars)

    audience = [
        ('#FFB900', 'Senior leadership', 'See what is really happening across the book of business, without the filter.'),
        ('#06D6A0', 'COOs', 'Give every team the same method, so results can be compared.'),
        ('#4CC9F0', 'Heads of AI or CTOs', 'Understand where a generic AI tool breaks, and what to build on instead.'),
        ('#FF6B6B', 'Account managers', 'Turn a hunch into evidence and a conversation you can have.'),
        ('#B388FF', 'Client service teams', 'Start with one account and a checklist you can run this week.'),
    ]
    audience_html = '\n'.join(
        f'<div style="border-top-color:{c}"><strong>{t}</strong><span>{d}</span></div>' for c, t, d in audience)

    stats = [('26', 'pages of playbook'), ('5', 'habits of the best teams'), ('4', 'CARE pillars'),
             ('11M+', 'client conversations analysed, anonymised')]
    stats_html = '\n'.join(f'<div><b>{n}</b><span>{l}</span></div>' for n, l in stats)

    chart = '''<svg viewBox="0 0 720 340" role="img" aria-label="Chart: a status report stays flat at on track while underlying sentiment declines. The window opens at the first sign of drift and closes at the decision to leave.">
            <rect x="330" y="30" width="140" height="250" fill="#FFB900" fill-opacity="0.16"/>
            <line x1="330" y1="30" x2="330" y2="280" stroke="#FFB900" stroke-dasharray="4 5"/>
            <line x1="470" y1="30" x2="470" y2="280" stroke="#FFB900" stroke-dasharray="4 5"/>
            <text x="400" y="52" text-anchor="middle" font-size="14" font-weight="800" letter-spacing="2.5" fill="#FFB900">THE WINDOW</text>
            <line x1="0" y1="72" x2="720" y2="72" stroke="#FFFBF0" stroke-dasharray="7 6" stroke-width="1.8"/>
            <text x="0" y="58" font-size="14" font-weight="600" fill="#FFFBF0">Status report: on track</text>
            <text x="0" y="116" font-size="14" font-weight="600" fill="#FFB900">Underlying sentiment</text>
            <polyline points="0,76 120,80 240,96 330,126 470,184 590,226 720,248" fill="none" stroke="#FFB900" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
            <circle cx="330" cy="126" r="10" fill="#000" stroke="#FFB900" stroke-width="5"/>
            <circle cx="470" cy="184" r="10" fill="#FF6B6B" stroke="#000" stroke-width="3"/>
            <line x1="0" y1="280" x2="720" y2="280" stroke="#6E665A"/>
            <text x="330" y="308" text-anchor="middle" font-size="14" font-weight="600" fill="#FFFBF0">First sign of drift</text>
            <text x="470" y="308" text-anchor="middle" font-size="14" font-weight="600" fill="#FFFBF0">Decision to leave</text>
          </svg>'''

    body = f'''
    {nav_html(2, active='Resources')}
    <div class="pb">
    <section class="pb-hero">
      <div class="pb-in">
        <div class="pb-hero__copy">
          <div class="pb-eyebrow">The Client Health Playbook &middot; Kaizan</div>
          <h1>See client risk before it&rsquo;s <span>too late.</span></h1>
          <div class="pb-rule"></div>
          <p class="pb-hero__sub">How teams that solved the problem did it, what the benchmark says separates slipping accounts from healthy ones, and a plan you can start today.</p>
          <ul class="pb-points">
            {point('#FFB900', 'Five habits of client teams that solved the problem, and the trap that catches each')}
            {point('#06D6A0', 'Top and bottom accounts side by side, from 11M+ client conversations')}
            {point('#4CC9F0', 'CARE: four pillars for scoring client relationship health')}
            {point('#FF6B6B', 'A do-it-yourself plan for any account, using tools you already have')}
          </ul>
        </div>

        <div class="pb-form" id="form">
          <form id="pb-form-el" novalidate method="post" target="_blank" action="{mc_post}" data-mc-json="{mc_json}"
                data-confirm="/client-health-playbook-confirmation/" data-pdf="/assets/playbook/client-health-playbook-uk.pdf">
            <div class="pb-eyebrow">The 2026 playbook</div>
            <h2>Download the playbook</h2>
            <p class="pb-form__sub">Enter your details and the PDF opens in a new tab.</p>
            <div class="pb-field"><label for="pb-email">Work email <span aria-hidden="true">*</span></label>
              <input id="pb-email" type="email" name="EMAIL" autocomplete="email" placeholder="you@company.com" required>
              <div class="pb-err" role="alert"></div></div>
            <div class="pb-field"><label for="pb-role">Job title <span aria-hidden="true">*</span></label>
              <select id="pb-role" name="JOBT" required>
                <option value="" disabled selected>Select your role</option>
                {options}
              </select>
              <div class="pb-err" role="alert"></div></div>
            {utm_inputs}
            <input type="hidden" name="tags" value="{PB_MC['tags']}">
            <div aria-hidden="true" style="position:absolute;left:-5000px"><input type="text" name="b_{PB_MC['u']}_{PB_MC['id']}" tabindex="-1" value=""></div>
            <button type="submit" class="pb-btn">Get the playbook</button>
            <div class="pb-fail" role="alert">Something went wrong. Please try again.</div>
            <p class="pb-consent">By submitting your details to Kaizan you are showing interest in our product and so we may contact you from time to time about our product and services. You may unsubscribe from these communications at any time. Please review our <a href="https://kaizan.ai/privacy-policy/">Privacy Policy</a> for information on how to unsubscribe and our privacy practices.</p>
          </form>
        </div>
      </div>
    </section>

    <section class="pb-stats"><div class="pb-in">
      {stats_html}
    </div></section>

    <section class="pb-sec"><div class="pb-in">
      <div class="pb-eyebrow">01 &middot; Unique insights</div>
      <h2>Most teams learn a client is unhappy <span class="pb-hl">too late</span> to change the outcome.</h2>
      <p class="pb-lede">The cause is rarely a lack of care. It is how relationship health gets measured: monthly, from memory, one account manager at a time. Three numbers from the playbook.</p>
      <div class="pb-nums">
        {number('#FFB900', '45%', 'of marketers named lack of proactivity as the number one reason they reviewed agencies.', 'RSW/US 2024 Agency New Business Report')}
        {number('#06D6A0', '2.2&times;', 'more risks logged by top accounts than bottom accounts: 15.3 against 6.9 a year.', 'A quiet risk register is the warning sign')}
        {number('#4CC9F0', '7.1', 'CSAT where measured, for top and bottom accounts alike. Top accounts are measured 41 times a year, bottom 14.', 'The CSAT gap is a measurement gap')}
      </div>
    </div></section>

    <section class="pb-sec pb-dark"><div class="pb-in pb-window">
      <div class="pb-window__copy">
        <div class="pb-eyebrow">02 &middot; The window</div>
        <h2>Relationships erode. They rarely snap.</h2>
        <p>Status updates say a project is on track. The sentiment underneath says otherwise. Between the first sign of drift and a client&rsquo;s decision to leave, there is a window.</p>
        <p>Visibility gives you the opportunity to act while it&rsquo;s still open.</p>
      </div>
      {chart}
    </div></section>

    <section class="pb-sec"><div class="pb-in">
      <div class="pb-eyebrow">03 &middot; What&rsquo;s inside</div>
      <h2>What the best client teams do <span class="pb-hl">differently</span></h2>
      <p class="pb-lede">Five habits from client service leaders who solved the problem in practice. None of them started with a perfect system. Each comes with the trap that catches teams who adopt it half-heartedly.</p>
      <div class="pb-habits">
        {habits_html}
      </div>
    </div></section>

    <section class="pb-sec pb-dark"><div class="pb-in">
      <div class="pb-eyebrow">04 &middot; The CARE framework</div>
      <h2 style="max-width:900px">CARE: a <span class="pb-hl">leading indicator</span>, not a retrospective score</h2>
      <p class="pb-lede">Four pillars, each assessed on its own, because strength in one does not make up for weakness in another. The playbook shows the benchmark behind each.</p>
      <div class="pb-care">
        {pillars_html}
      </div>
    </div></section>

    <section class="pb-sec"><div class="pb-in">
      <div class="pb-eyebrow">05 &middot; Who it&rsquo;s for</div>
      <h2>If you care about client retention and growth, <span class="pb-hl">this is for you.</span></h2>
      <div class="pb-aud">
        {audience_html}
        <div class="pb-aud__tag"><em>Industry</em><strong>Professional services</strong></div>
      </div>
    </div></section>

    <section class="pb-cta"><div class="pb-in">
      <div class="pb-cta__text">
        <h2>Start with <span>one account.</span></h2>
        <p>Gather the context for one account, run it through AI, and see how much of the picture you can build today.</p>
      </div>
      <a class="pb-btn" href="#form">Get the playbook</a>
    </div></section>

    <div class="pb-sources"><div class="pb-in">
      Sources: Kaizan, The Client Service Benchmark 2026, Vol. 01, May 2026 &middot; Kaizan customer averages, kaizan.ai, November 2026 &middot; 2024 RSW/US New Year Outlook Report (coverage on vktr.com). Benchmark figures cover 12 months of anonymised calls, emails and chat messages.
    </div></div>
    </div>
    {footer_html(2)}
    {js}
    '''
    return page_head('The Client Health Playbook', 2,
                     'See client risk before it is too late. A free playbook on the habits of the best client '
                     'teams, the CARE framework and a plan you can start today.',
                     extra_head=css) + body + page_foot()


def render_about() -> str:
    body = f'''
    {nav_html(1, active='About')}

    <!-- HERO -->
    <section class="kz-about-hero">
      <div class="kz-eyebrow">Founder&rsquo;s Letter · Kaizan</div>
      <h1 class="kz-h1" style="margin:22px 0 0;max-width:1200px;">
        Kaizan: a proactive system of <span class="kz-mark">intelligence</span> for client service
      </h1>
    </section>

    <!-- ESSAY -->
    <article class="kz-essay">
      <aside class="kz-about-byline">
        <img class="photo" src="../assets/img/people/glen-calvert.png" alt="Glen Calvert" loading="lazy">
        <div class="name">Glen Calvert</div>
        <div class="meta">Co-founder &amp; CEO, Kaizan</div>
      </aside>
      <div class="kz-essay-body">

        <p class="kz-essay-pull">
          Services is the largest sector of the modern economy. It&rsquo;s also the least instrumented.
          Most departments have an operating system of record. Manufacturing has ERP. Trading has Bloomberg.
          Finance has Xero. Engineering has Github. The multi-trillion-dollar industry of people who serve
          clients for a living has a CRM - but a CRM is a sales and marketing tool. It was built to
          track the journey to a signature, not the years of work that come after it; delivering performance
          and value to the client, nurturing the relationship, delivering multiple projects globally, and
          becoming a true partner to that business. What this industry needs has never existed: an
          organisational brain with total context and knowledge on every aspect of every client relationship.
          A unified system of intelligence that fuses the external signals of the client and their sector,
          with the internal context of the work being delivered, on every account, in real time across calls,
          emails, chat messages, docs, reports and tool updates. It needs a Client Super Intelligence.
        </p>

        <p>Here&rsquo;s what its absence costs in practice.</p>

        <p>
          A senior account director at a marketing agency in London runs six clients. Her job is to be the
          domain expert in each - every campaign, every stakeholder, every promise made on every call.
          Instead, her Monday is spent reconstructing it from Slack, timesheets, and her inbox. By 11am
          she&rsquo;s on a call with a CMO firefighting an issue from last week, the full context of which
          she doesn&rsquo;t have. She works 60 hours &amp; does almost no actual client thinking.
        </p>

        <p>
          The same director, on Kaizan, has her AI Assistant throughout the day taking care of the admin,
          updating systems and notifying her to info she needs to know about. With AI Helpers working on
          every account 24/7 - suggesting ways to improve campaigns, tending to relationships that
          have gone quiet, and improving efficiency by cutting the manual chasing and synthesis work buried in signals from calls she wasn&rsquo;t on.
          By 7:30am her phone has a brief on every account and a pre-brief for the CMO call. Market intel
          is drafted and sent directly to her. She is, finally, the domain expert she was hired to be, across
          every account globally, in real time. The 35 hours she gets back go to strategy, interacting with
          her AI Helpers as a thought partner, using that time to grow the account, and the relationships that decide whether the account grows or not.
        </p>

        <p>
          That&rsquo;s one role. Now multiply it by every Account Manager, Client Service Manager,
          Chief Client Officer &amp; client delivery team in every company in the world that relies on
          person-to-person client management. The judgement that used to live in human heads - invisible to the company, unknowable to the client, &amp; impossible to compound - finally has a home.
        </p>

        <p>
          There&rsquo;s a second cost no-one talks about. Without an organisational brain housing your comms,
          knowledge, decisions and workflows. You&rsquo;re not ready for the era where Agents need context
          to complete tasks. If you rely on client relationships to thrive, you need an AI strategy that
          unlocks the value held across your conversations, systems and output being delivered for clients.
        </p>

        <p>
          For decades, the industry&rsquo;s answer has been that client work is too human to measure:
          too qualitative, too relational. There&rsquo;s truth in that. But the deeper reason is simpler.
          The technology didn&rsquo;t exist. The signal was always there, trapped in conversations no software
          could read. AI and Agents change that. Conversations are computable now, and with them, everything
          that was impossible becomes table stakes.
        </p>

        <p>
          That&rsquo;s why Pravin &amp; I started Kaizan. We spent time inside some of the most demanding
          service first companies in the world. The demand has always been there. The technology finally is too.
        </p>

        <p>
          <strong>We&rsquo;re building Kaizan as the first client success software built for client service &amp; account
          management centric companies</strong>: an organisational brain with total knowledge of every client,
          every product and service, and what you should do next to scale and protect your clients. By unlocking the
          value held in communication interactions alongside docs, reports and system updates. And benchmarked
          the across every account. It turns the collective judgement of that company into infrastructure.
          Not a dashboard. Not a copilot. <strong>The system of record for the work of serving clients</strong>
          and the first one in history that gets smarter every day it&rsquo;s switched on.
        </p>

        <div style="margin-top:32px;">
          <!-- The three technologies are an exclusive accordion (<details name>):
               one open at a time, first open by default; styled in about.css. -->
          <div class="kz-eyebrow" style="color:#FFB900;">At the core of Kaizan are three technologies</div>
        </div>

        <details class="kz-essay-tech" name="kz-tech" open>
          <summary class="row"><span class="num">01</span><h3>Collective intelligence and AI helpers, always on.</h3><span class="tg" aria-hidden="true"></span></summary>
          <div class="tech-body">
          <p>
            Every CRM in the world was built to be a passive filing cabinet in a UI built for humans to use
            as the system for sales and marketing. And retro fitted for CS. What you put in is what you get
            out, and none of it learns. Kaizan inverts this. Because the brain observes every interaction
            and every deliverable across every client, it builds a continuously updating model of what great
            client service actually looks like inside that business, improving processes as it learns which patterns of engagement
            predict renewal, which stakeholders matter, which interventions move accounts from amber to green,
            which campaigns turn ordinary relationships into expansion.
          </p>
          <p>
            For the first time, a team can benchmark its own work across every client, every project, and
            every stakeholder. And put a number on the value of client service and productivity it has never been able to
            quantify before. Every meeting, every email, every outcome makes the brain sharper, not just
            for the account it came from, but for every account the company runs. This helps teams achieve better
            outcomes. It also gives client teams a reliable source of truth.
          </p>
          </div>
        </details>

        <details class="kz-essay-tech" name="kz-tech">
          <summary class="row"><span class="num">02</span><h3>Semantic understanding of the client relationship.</h3><span class="tg" aria-hidden="true"></span></summary>
          <div class="tech-body">
          <p>
            Kaizan unlocks the value in your most valuable data set, every conversation with clients, vendors,
            partners and internally. To Kaizan, those are the raw materials of something alive: a relationship,
            with history, mood, sentiment, stakeholders, and silences that say more than any reply. The brain
            has memory, and can spot a problem early from a single message or a change in tone: the procurement lead who went quiet on Slack is the same person
            who pushed back on pricing three quarters ago and the same person whose boss just changed on LinkedIn.
            It sees the shape of the account across
            <strong>Client satisfaction on the work being done, Activity with stakeholders, Relationship strength,
            and Expansion opportunities - the CARE framework</strong> - which updates every second
            and gives Agents better answers and context in which to act, whether that is between meetings or in each
            quarter&rsquo;s review and planning cycle.
          </p>
          </div>
        </details>

        <details class="kz-essay-tech" name="kz-tech">
          <summary class="row"><span class="num">03</span><h3>Agentic execution for the account manager.</h3><span class="tg" aria-hidden="true"></span></summary>
          <div class="tech-body">
          <p>
            People pointing and clicking UIs is evolving. The best account manager in any firm has never
            been the one with the best dashboard. The future is interacting with AI Helpers conversationally
            as they go off and complete tasks with context beyond what the person has ever had available to them.
            Kaizan&rsquo;s AI Helpers don&rsquo;t just observe and report - they act and do the work.
            They surface a stakeholder gap, keep the stakeholder engaged, and draft the outreach. They prep the brief before the meeting and
            write the follow-up after it. They flag the account at risk, propose the intervention, and suggest practical steps to reduce that risk.
            <strong>Signal → Work → Completion</strong>, run continuously, so that human judgement is spent
            where it matters and everything else gets handled. This can increase revenue on existing accounts.
          </p>
          </div>
        </details>

        <div class="kz-essay-tech">
          <p>
            The result is software that doesn&rsquo;t just store client data, it reasons about relationships,
            executes on the team&rsquo;s behalf, and gives you the ability to offer clients what they crave,
            that their account is being worked on 24/7 by an all-knowing team of Client Service Managers and
            their AI Helpers.
          </p>
          <p style="margin-top:18px;">
            In knowledge centric industries and an AI-native economy, the work itself gets cheaper. Judgement
            about which clients to serve, how to serve them, and what great actually looks like becomes the
            entire game. The ones that keep it in their people&rsquo;s heads will get commoditised.
            The company that turns that judgement into infrastructure will compound an asset their competitors
            can&rsquo;t see.
          </p>
          <div class="kz-essay-pull" style="font-size:26px;margin-top:24px;">
            Welcome to the era of always-on elite client service.
          </div>
        </div>

        <div class="kz-essay-sign-off">Glen</div>
        <p class="kz-about-name">The name is a play on the word kaizen, the Japanese idea of continuous improvement.
          Kaizan is client success software from Kaizan AI. It is not related to Kaizen, Kizen or Kaizenflow AI.</p>
      </div>
    </article>

    <!-- CTA banner -->
    <section class="kz-about-cta">
      <div class="kz-about-cta-card">
        <div class="kz-eyebrow" style="color:rgba(10,10,10,.6);">If this resonates</div>
        <h2 class="head">Run a services business? Want to help us build this?</h2>
        <p class="sub">
          The best conversations we have are with operators who already feel the problem in their bones - and the best hires we&rsquo;ve made come from the same place.
        </p>
        <div class="kz-flex" style="gap:12px;flex-wrap:wrap;">
          <a class="btn" href="/demo/">Book time with Glen →</a>
          <!-- TODO: re-enable "See open roles" once careers content is ready.
          <a class="btn" href="../careers/" style="background:transparent;color:#0A0A0A;border:1px solid #0A0A0A;">See open roles →</a>
          -->
        </div>
      </div>
    </section>

    <!-- INVESTORS -->
    <section class="kz-investors">
      <div class="kz-investors-grid">
        <div>
          <div class="kz-eyebrow">Investors</div>
          <h2 class="kz-h2" style="margin-top:10px;">Backed by people who&rsquo;ve lived it.</h2>
          <div class="kz-investors-logos">
            <div class="cell"><img src="../assets/img/inv-pembroke.png" alt="Pembroke VCT"></div>
            <div class="cell"><img src="../assets/img/inv-velocity.png" alt="Velocity Capital"></div>
            <div class="cell"><img src="../assets/img/inv-repeat.svg" alt="Repeat Ventures"></div>
          </div>
        </div>
      </div>
    </section>

    {footer_html(1)}
    '''
    return page_head('Our Story: Intelligence for Client Service', 1,
                     'Why Glen Calvert and Pravin Paratey founded Kaizan in London: client success software for agencies, consultancies and professional services firms.',
                     extra_head=ld_script([
                         ld_webpage('About Kaizan',
                                    'Why Kaizan was founded: a proactive system of intelligence for client service and account management teams.',
                                    kind='AboutPage', about={'@id': LD_ORG_ID}),
                     ], ident='about') + '\n        '
                                + f'<link rel="stylesheet" href="../assets/css/about.css{asset_v("assets/css/about.css")}">') + body + page_foot()


# Mailchimp embedded-form endpoints for the July free-coffee campaign.
MC_POST = 'https://kaizan.us6.list-manage.com/subscribe/post?u=b61e5cb1cebf0c30b44ebb455&id=40f0f855d8&f_id=006befe5f0'
MC_JSON = 'https://kaizan.us6.list-manage.com/subscribe/post-json?u=b61e5cb1cebf0c30b44ebb455&id=40f0f855d8&f_id=006befe5f0'
MC_HONEYPOT = 'b_b61e5cb1cebf0c30b44ebb455_40f0f855d8'
# Newsletter footer form: Mailchimp tag ID (not name) and hidden attribution merge fields.
NEWSLETTER_MC_TAGS = '3789803'
NEWSLETTER_UTM_FIELDS = [
    ('UTMSRC', 'utm_source'), ('UTMMED', 'utm_medium'), ('UTMTRM', 'utm_term'),
    ('UTMQRPLC', 'qr_placement'), ('UTMCTA', 'utm_cta'),
    ('UTMCAMP', 'utm_campaign'), ('UTMCONT', 'utm_content'),
    ('UTMCOUNTRY', 'utm_country'),
    ('UTMUSP', 'utm_usp'), ('UTMANGLE', 'utm_angle'), ('UTMHOOK', 'utm_hook'),
    ('GCLID', 'gclid'), ('UTMID', 'utm_id'), ('UTMADGROUP', 'utm_adgroup'),
]


JULY_OFFER_STYLE = '''
<style>
  .july-wrap { max-width: 1140px; margin: 0 auto; padding: 0 24px; }
  .july-hero { display: grid; grid-template-columns: 1.05fr 1fr; gap: 60px; align-items: center; padding: 80px 0 64px; }
  .july-hero-head { position: relative; display: inline-block; }
  .july-rays { position: absolute; top: -68px; left: -78px; width: 200px; height: 200px; pointer-events: none; }
  .july-hero h1 { font-size: 72px; line-height: 0.98; letter-spacing: -0.02em; margin: 0; color: var(--kz-ink); }
  .july-hero .july-lede { font-size: 18px; line-height: 1.55; color: var(--kz-ink-soft, #6b6b6b); margin: 22px 0 0; max-width: 440px; }
  .july-imgwrap { border-radius: 22px; overflow: hidden; box-shadow: 0 24px 60px -24px rgba(0,0,0,.30); }
  .july-imgwrap img { display: block; width: 100%; height: auto; }
  .july-form { background: #fff; border: 1px solid rgba(0,0,0,.07); border-radius: 18px; padding: 34px; margin-top: 30px; max-width: 560px;
               box-shadow: 0 2px 0 rgba(0,0,0,.03), 0 22px 54px -22px rgba(0,0,0,.24); }
  .july-form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
  .july-form label { display: block; font-size: 14px; font-weight: 600; color: var(--kz-ink); margin: 0 0 8px; }
  .july-form input, .july-form select { width: 100%; padding: 15px 16px; font-size: 16px; border: 1px solid rgba(0,0,0,.16); border-radius: 12px;
                                        font-family: inherit; color: var(--kz-ink); background: #fff; }
  .july-form input:focus, .july-form select:focus { outline: none; border-color: var(--kz-yellow); box-shadow: 0 0 0 3px rgba(255,185,0,.25); }
  .july-form .kz-btn { width: 100%; justify-content: center; margin-top: 14px; padding: 15px 22px; font-size: 16px; }
  .july-msg { display: none; margin: 14px 0 0; font-size: 15px; font-weight: 500; }
  .july-steps { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; max-width: 1140px; margin: 0 auto; padding: 0 24px; }
  .july-step { background: #fff; border: 1px solid rgba(0,0,0,.07); border-radius: 16px; padding: 26px;
               box-shadow: 0 12px 30px -18px rgba(0,0,0,.16); }
  .july-badge { display: inline-flex; align-items: center; justify-content: center; width: 30px; height: 30px; border-radius: 8px;
                background: var(--kz-yellow); color: var(--kz-ink); font-weight: 700; font-size: 15px; }
  .july-steplabel { display: inline-block; margin-left: 10px; font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--kz-ink-soft, #6b6b6b); vertical-align: middle; }
  .july-step h3 { font-size: 20px; margin: 16px 0 8px; color: var(--kz-ink); }
  .july-step p { margin: 0; color: var(--kz-ink-soft, #6b6b6b); line-height: 1.5; }
  .july-fine { text-align: center; font-size: 16px; color: var(--kz-ink-soft, #6b6b6b); margin: 30px auto 96px; }
  @media (max-width: 900px) {
    .july-hero { grid-template-columns: 1fr; gap: 34px; padding: 52px 0 44px; }
    .july-hero h1 { font-size: 48px; }
    .july-form { max-width: none; }
    .july-steps { grid-template-columns: 1fr; }
  }
  @media (max-width: 460px) { .july-form-row { grid-template-columns: 1fr; } }
</style>
'''

JULY_OFFER_SCRIPT = '''
<script>
// Submit the inline form to Mailchimp via JSONP so the visitor stays on the page
// and we can show an inline confirmation. If JS is unavailable, the form still
// POSTs normally to Mailchimp (progressive enhancement via the form action).
(function () {
  var form = document.getElementById('kz-coffee-form');
  if (!form) return;
  var msg = document.getElementById('kz-coffee-msg');
  var jsonUrl = form.getAttribute('data-mc-json');
  function show(text, ok) {
    if (!msg) return;
    msg.textContent = text;
    msg.style.color = ok ? 'var(--kz-ink)' : '#b00020';
    msg.style.display = 'block';
  }
  form.addEventListener('submit', function (e) {
    if (!jsonUrl) return;                 // no-JS / no endpoint -> normal POST
    e.preventDefault();
    var emailEl = form.querySelector('[name=EMAIL]');
    if (!emailEl || !emailEl.value) { show('Please enter your email.', false); return; }
    var params = new URLSearchParams(new FormData(form)).toString();
    var cb = 'mccb_' + Date.now();
    var s;
    window[cb] = function (data) {
      try {
        if (data && data.result === 'success') {
          form.reset();
          form.style.display = 'none';
          var succ = document.getElementById('kz-success');
          if (succ) succ.style.display = 'block';
        } else {
          var m = (data && data.msg) ? String(data.msg).replace(/^\\d+\\s*-\\s*/, '') : 'Something went wrong \ - please try again.';
          show(m, false);
        }
      } finally {
        delete window[cb];
        if (s && s.parentNode) s.parentNode.removeChild(s);
      }
    };
    s = document.createElement('script');
    s.src = jsonUrl + '&' + params + '&c=' + cb;
    s.onerror = function () { show('Network error \ - please try again.', false); };
    document.body.appendChild(s);
  });
})();
</script>
'''


def render_july_offer() -> str:
    """Campaign landing page: /marketing/july-offer/ - free iced-coffee offer.

    Collects email + role via a Mailchimp pop-up, which then reveals the offer
    code. Submitting the inline form opens the pop-up; the Mailchimp embed script
    goes in MAILCHIMP_POPUP (injected into <head> alongside the page styles)."""
    role_options = '<option value="">Select your role…</option>\n                  ' + '\n                  '.join(
        f'<option>{E(name)}</option>' for _, name in PERSONA_LIST
    ) + '\n                  <option>Other</option>'
    # Sun-ray burst wrapping the top-left corner of the heading (tapered rays,
    # thick at the base, coming to a fine point - drawn as triangles).
    import math
    C, R_IN, R_OUT, W = 60, 22, 56, 0.5  # centre, inner gap, ray length, half base-width
    def ray(d):
        a = math.radians(d)
        dx, dy = math.cos(a), math.sin(a)
        px, py = -dy, dx                      # perpendicular
        ix, iy = C + R_IN * dx, C + R_IN * dy  # base centre
        ox, oy = C + R_OUT * dx, C + R_OUT * dy  # tip
        return (f'{ix + W*px:.1f},{iy + W*py:.1f} '
                f'{ox:.1f},{oy:.1f} '
                f'{ix - W*px:.1f},{iy - W*py:.1f}')
    rays = ''.join(f'<polygon points="{ray(d)}"/>' for d in range(150, 331, 30))
    rays_svg = (
        '<svg class="july-rays" viewBox="0 0 120 120" aria-hidden="true">'
        f'<g fill="var(--kz-yellow)" stroke="var(--kz-yellow)" stroke-width="1.6" '
        f'opacity="0.55" stroke-linejoin="round" stroke-linecap="round">{rays}</g>'
        '</svg>'
    )
    body = f'''
    {nav_html(2)}

    <section class="july-wrap">
      <div class="july-hero">
        <div>
          <div class="july-hero-head">{rays_svg}<h1>Iced coffees on us!</h1></div>
          <p class="july-lede">
            Pop in your email and role and we&rsquo;ll hand you a code for a free iced
            coffee on <strong>Thursday 30 July</strong>. Our way of beating the heat, and saying hello.
          </p>

          <form id="kz-coffee-form" class="july-form" action="{MC_POST}" method="post" target="_blank"
                data-mc-json="{MC_JSON}" novalidate>
            <div class="july-form-row">
              <div>
                <label for="mce-EMAIL">Work email</label>
                <input id="mce-EMAIL" name="EMAIL" type="email" placeholder="you@company.com" autocomplete="email" required>
              </div>
              <div>
                <label for="mce-ROLE">Your role</label>
                <select id="mce-ROLE" name="ROLE">
                  {role_options}
                </select>
              </div>
            </div>
            <!-- Tag every landing-page signup so the voucher automation fires; do not remove -->
            <input type="hidden" name="tags" value="july-coffee">
            <!-- Mailchimp bot-prevention field, keep, do not remove -->
            <div style="position:absolute;left:-5000px;" aria-hidden="true">
              <input type="text" name="{MC_HONEYPOT}" tabindex="-1" value="">
            </div>
            <button type="submit" name="subscribe" class="kz-btn kz-btn-yellow">Claim your free iced coffee →</button>
            <p class="kz-consent">By submitting your details to Kaizan you are showing interest in our product and so we may contact you from time to time about our product and services. You may unsubscribe from these communications at any time. Please review our <a href="https://kaizan.ai/privacy-policy/">Privacy Policy</a> for information on how to unsubscribe and our privacy practices.</p>
            <p id="kz-coffee-msg" class="july-msg" role="status" aria-live="polite"></p>
          </form>

          <div id="kz-success" style="display:none; text-align:center; padding:32px; background:#FFB900; border-radius:16px; font-family:Arial, sans-serif;">
            <h2 style="margin:0 0 8px; color:#000; font-size:28px; font-weight:bold;">You're in! ☕</h2>
            <p style="margin:0 0 16px; color:#000; font-size:16px;">Show this at the counter at Kaffeine to claim your free iced coffee:</p>
            <div style="display:inline-block; background:#000; color:#FFB900; font-size:30px; font-weight:bold; letter-spacing:0.15em; padding:16px 28px; border-radius:12px;">KAIZAN</div>
            <p style="margin:16px 0 0; color:#000; font-size:13px;">We've also emailed this to you, check your inbox in a few minutes.</p>
          </div>
        </div>

        <div class="july-imgwrap">
          <img src="{relpath(2)}assets/img/marketing/july-offer-coffee.png"
               alt="Four hands holding iced coffees with sleeves reading: Survived another client call? Have a coffee on us. Kaffeine x Kaizan."
               decoding="async">
        </div>
      </div>
    </section>

    <section class="july-steps">
      <div class="july-step">
        <div><span class="july-badge">1</span><span class="july-steplabel">Step 01</span></div>
        <h3>Tell us who you are</h3>
        <p>Enter your email and role in the quick pop-up.</p>
      </div>
      <div class="july-step">
        <div><span class="july-badge">2</span><span class="july-steplabel">Step 02</span></div>
        <h3>Get your code</h3>
        <p>We&rsquo;ll email you your code - show the email to the baristas at Kaffeine.</p>
      </div>
      <div class="july-step">
        <div><span class="july-badge">3</span><span class="july-steplabel">Step 03</span></div>
        <h3>Enjoy the coffee</h3>
        <p>Show your code at Kaffeine and enjoy an iced coffee on Kaizan.</p>
      </div>
    </section>

    <p class="july-fine">Valid <strong>Thursday 30 July</strong> only at <strong>Kaffeine</strong>, <strong>15 Eastcastle Street, London W1W 8DY</strong>. One coffee per person, while stocks last.</p>

    {JULY_OFFER_SCRIPT}
    {footer_html(2)}
    '''
    return page_head('Free iced coffee this July', 2,
                     "Iced coffee's on us this July: enter your email and role to get your free coffee code.",
                     extra_head='<meta name="robots" content="noindex">\n        ' + JULY_OFFER_STYLE) + body + page_foot()



# ─────────────────────────────────────────────────────────────────────
# DARUMA - new-year 2027 gift campaign at /daruma/. Account directors and heads
# of client services request a Daruma doll for their desk, set one client goal
# for 2027 and colour in the first eye. The insert card's QR links to #share.
#
# Requests go to the Mailchimp "Lead magnets" audience (d42e1256b5) through its
# classic embedded form (f_id 003fefe5f0; without one the endpoint 404s), submitted
# via JSONP from assets/js/daruma.js like the footer newsletter. Fields use the
# audience's merge tags: FNAME, LNAME, EMAIL, JOBT, COMPNAME, ADDRESS (address
# type) and the UTM fields. DARUMA_MC_TAG is the numeric ID of the daruma tag
# (Mailchimp only takes tag IDs); empty sends the request untagged.
DARUMA_MC_JSON = ('https://kaizan.us6.list-manage.com/subscribe/post-json'
                  '?u=b61e5cb1cebf0c30b44ebb455&id=d42e1256b5&f_id=003fefe5f0')
DARUMA_MC_HONEYPOT = 'b_b61e5cb1cebf0c30b44ebb455_d42e1256b5'
DARUMA_MC_TAG = '3789804'
DARUMA_HASHTAG = '#KaizanDaruma'
DARUMA_CLOSES = ''   # e.g. 'Friday 11 December'; empty leaves the closing date out


def daruma_svg(cls: str = '', left: bool = False, right: bool = False, interactive: bool = False) -> str:
    """The Daruma, drawn like the insert card: red body, cream face, blank eyes.
    `left`/`right` are the doll's own eyes (its left is the viewer's right)."""
    def eye(side, cx, on):
        pupil = f'<circle class="dm-pupil{" is-on" if on else ""}" cx="{cx}" cy="90" r="10"/>'
        ring = f'<circle class="dm-eye-ring" cx="{cx}" cy="90" r="15"/>'
        if not interactive:
            return ring + pupil
        return (f'<g class="dm-eye" data-eye="{side}" role="button" tabindex="0" '
                f'aria-label="Colour in its {side} eye" aria-pressed="{"true" if on else "false"}">'
                f'<circle class="dm-eye-hit" cx="{cx}" cy="90" r="22"/>{ring}{pupil}</g>')
    stripes = ''.join(f'<rect x="{x}" y="150" width="9" height="34" rx="4.5"/>' for x in range(60, 140, 14))
    return f'''<svg class="dm-doll {cls}" viewBox="0 0 200 224" role="img" aria-label="A red Daruma doll with blank eyes">
          <ellipse class="dm-shadow" cx="100" cy="216" rx="70" ry="7"/>
          <g class="dm-body-g">
            <path class="dm-body" d="M100 8C158 8 188 62 188 124C188 184 152 212 100 212C48 212 12 184 12 124C12 62 42 8 100 8Z"/>
            <g class="dm-stripes">{stripes}</g>
            <ellipse class="dm-face" cx="100" cy="94" rx="60" ry="50"/>
            <path class="dm-brow" d="M50 70Q70 52 92 66M108 66Q130 52 150 70"/>
            {eye("right", 76, right)}{eye("left", 124, left)}
            <path class="dm-beard" d="M66 124Q82 110 98 122M102 122Q118 110 134 124"/>
          </g>
        </svg>'''


def render_daruma() -> str:
    p = relpath(1)
    css, js = 'assets/css/daruma.css', 'assets/js/daruma.js'
    closes = f' Requests close {E(DARUMA_CLOSES)}.' if DARUMA_CLOSES else ''
    steps = [
        ('Choose one client goal for 2027.', dict()),
        ('Colour in its left eye (your right as you face it).', dict(left=True)),
        ('Keep it on your desk all year.', dict(left=True)),
        ('Hit the goal, then colour in the other eye.', dict(left=True, right=True)),
    ]
    steps_html = ''.join(f'''
          <li class="dm-step">
            <div class="dm-step-doll">{daruma_svg("dm-doll--sm", **kw)}</div>
            <span class="dm-step-n">{i}</span>
            <p>{E(t)}</p>
          </li>''' for i, (t, kw) in enumerate(steps, 1))
    goals = ['Keep every renewal', 'Grow a key account', 'Get closer to what clients really need']
    goals_html = ''.join(f'<li>{E(g)}</li>' for g in goals)
    box = [
        ('A Daruma doll', 'Blank eyes, ready for your goal.'),
        ('A card on the Daruma', 'What it is and how the two eyes work.'),
        ('A short note on kaizen', 'The Japanese idea of continuous improvement.'),
        ('A note from us', 'Why our name comes from kaizen.'),
    ]
    box_html = ''.join(f'<li><span class="dm-box-n">{i}</span><div><h4>{E(t)}</h4><p>{E(d)}</p></div></li>'
                       for i, (t, d) in enumerate(box, 1))
    chapters = [
        ('c. 500 AD', 'The monk who sat for nine years',
         'Daruma is the Japanese name for Bodhidharma, the monk who brought Zen Buddhism to China. '
         'Legend says he sat facing a cave wall in meditation for nine years, until his arms and legs '
         'wasted away. That&rsquo;s why the doll is round, with no arms or legs.',
         'bodhidharma-yoshitoshi-1887.jpg', 'Bodhidharma, Tsukioka Yoshitoshi, 1887',
         'A woodblock print of Bodhidharma in a red robe, meditating under a full moon'),
        ('1600s&ndash;1700s', 'The toy that always gets back up',
         'Self-righting toys called <i>okiagari-koboshi</i>, &ldquo;little monks who get back up&rdquo;, '
         'were popular around Kyoto and Osaka by the mid-1600s. Zen painters like Hakuin Ekaku painted '
         'Daruma again and again, and the two ideas met: a tough, unshakeable monk who can&rsquo;t be '
         'knocked down.',
         'daruma-hakuin.jpg', 'Portrait of Daruma, Hakuin Ekaku, 1700s',
         'An ink painting of Daruma with a heavy brow and beard'),
        ('1760s', 'Takasaki and the first Daruma dolls',
         'At the Shorinzan Daruma Temple in Takasaki, north-west of Tokyo, the head priest Togaku carved '
         'wooden moulds so local people could make papier-m&acirc;ch&eacute; Daruma themselves and sell '
         'them as New Year charms. Takasaki still makes about 80% of Japan&rsquo;s Daruma today.',
         'takasaki-darumaji-shrine.jpg', 'Daruma at Shorinzan Darumaji, Takasaki',
         'Red Daruma dolls of many sizes stacked at a temple shrine'),
        ('Today', 'One eye now, one eye later',
         'People buy a Daruma with blank eyes at New Year. They set a goal and paint in its left eye, '
         'then paint the right eye when the goal is done. At the end of the year old Daruma go back to '
         'the temple to be thanked and burned, and a new one comes home.',
         'takasaki-darumaji-dolls.jpg', 'Daruma at Shorinzan Darumaji, Takasaki',
         'A close-up of red Daruma dolls with painted gold patterns and eyes'),
    ]
    chapters_html = ''.join(f'''
            <li class="dm-chapter">
              <figure class="dm-chapter-fig">
                <img src="{p}assets/img/daruma/{img}{asset_v('assets/img/daruma/' + img)}" alt="{alt}" loading="lazy" decoding="async">
                <figcaption>{cap}</figcaption>
              </figure>
              <div class="dm-chapter-text">
                <span class="dm-chapter-date">{date}</span>
                <h3>{title}</h3>
                <p>{text}</p>
              </div>
            </li>''' for date, title, text, img, cap, alt in chapters)
    def _dm_icon(paths):
        return ('<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" '
                f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{paths}</svg>')
    steps_icon = _dm_icon('<path d="M3 20h5v-5h5v-5h5V5h3"/>')
    people_icon = _dm_icon('<circle cx="9" cy="8" r="3"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/>'
                           '<circle cx="17" cy="9" r="2.5"/><path d="M16 14.2c2.9.4 5 2.8 5 5.8"/>')
    loop_icon = _dm_icon('<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 5v6h-6"/>')
    post_text = ('My 2027 client goal is set and the first eye is coloured in. '
                 f'Thanks @Kaizan for the Daruma. {DARUMA_HASHTAG}')
    li_url = 'https://www.linkedin.com/feed/?shareActive=true&text=' + quote(post_text)

    def field(name, label, typ='text', auto='', req=True, wide=False, hint=''):
        opt = '' if req else ' <span class="dm-opt">(optional)</span>'
        return f'''
              <div class="dm-field{" dm-field--wide" if wide else ""}">
                <label for="dm-{name}">{label}{opt}</label>
                <input id="dm-{name}" name="{name}" type="{typ}"{f' autocomplete="{auto}"' if auto else ''}{" required" if req else ""}{f' placeholder="{hint}"' if hint else ''}>
                <span class="dm-err" aria-live="polite"></span>
              </div>'''

    # The form shows who you are first; the address half opens with "Continue", so the
    # card starts the same height as "What's in the box" beside it.
    fields_you = ''.join([
        field('firstname', 'First name', auto='given-name'),
        field('lastname', 'Last name', auto='family-name'),
        field('email', 'Work email', 'email', 'email', wide=True, hint='you@agency.com'),
        field('jobtitle', 'Job title', auto='organization-title'),
        field('company', 'Company', auto='organization'),
    ])
    fields_post = ''.join([
        field('address1', 'Address', auto='address-line1', wide=True),
        field('address2', 'Address line 2', auto='address-line2', req=False, wide=True),
        field('city', 'Town or city', auto='address-level2'),
        field('zip', 'Postcode', auto='postal-code'),
    ])

    # Hidden attribution fields (same set as the trial / playbook forms), filled from the URL by daruma.js.
    utm_hidden = ''.join(
        f'<input type="hidden" name="{tag}" value="" data-utm="{param}">' for tag, param in TRIAL_UTM_FIELDS)

    body = f'''
    {nav_html(1)}
    <main class="dm">
      <section class="dm-hero">
        <div class="dm-hero-inner">
          <div class="dm-hero-copy">
            <h1 class="dm-h1">A Daruma for your 2027 client goal.</h1>
            <p class="dm-lede">A Japanese good-luck charm for setting a goal and sticking with it. Its eyes
              are blank on purpose. Tell us where your desk is and request one, free.</p>
            <div class="dm-cta">
              <a class="kz-btn kz-btn-yellow dm-pill" href="#request">Get your Daruma</a>
              <a class="kz-btn kz-btn-ghost dm-pill" href="#how">How it works</a>
            </div>
            <p class="dm-small">Free &middot; UK addresses &middot; In time for the new year</p>
          </div>
          <div class="dm-hero-art">
            <div class="dm-stage">{daruma_svg("dm-doll--hero", interactive=True)}</div>
            <p class="dm-tip" aria-live="polite">Set your goal: tap its left eye.</p>
            <button type="button" class="dm-again" hidden>Start again</button>
          </div>
        </div>
      </section>

      <section class="dm-how" id="how">
        <div class="dm-wrap">
          <h2 class="dm-h2">Two eyes, one goal.</h2>
          <p class="dm-sub">Daruma start the year with blank eyes. You give them their first one.</p>
          <ol class="dm-steps">{steps_html}
          </ol>
          <div class="dm-goals">
            <span class="dm-goals-label">Need a goal?</span>
            <ul>{goals_html}</ul>
          </div>
        </div>
      </section>

      <section class="dm-story" id="story">
        <div class="dm-wrap">
          <header class="dm-story-head">
            <div>
              <span class="dm-kicker">The story of the Daruma</span>
              <h2 class="dm-story-h2">Fall down seven times, get up eight.</h2>
              <p class="dm-story-lede">That&rsquo;s <i>nana korobi ya oki</i>, the Japanese proverb every Daruma
                carries. Give one a push and its weighted base rocks it straight back up. Here&rsquo;s how a
                Zen monk became Japan&rsquo;s favourite way to set a goal.</p>
            </div>
            <p class="dm-vert" lang="ja" aria-hidden="true">七転び八起き</p>
          </header>
          <ol class="dm-chapters">{chapters_html}
          </ol>
          <aside class="dm-face-guide">
            <div class="dm-face-doll">{daruma_svg("dm-doll--guide")}</div>
            <div>
              <h3>Read the face</h3>
              <ul>
                <li><b>Eyebrows</b> shaped like cranes, and <b>a beard</b> like a turtle&rsquo;s shell. In
                  Japan the crane is said to live a thousand years and the turtle ten thousand, so the face
                  is a wish for a long life.</li>
                <li><b>Red</b> for the robe Bodhidharma wore. In Japan red is also thought to keep bad luck away.</li>
                <li><b>Blank eyes</b> until the owner gives it a goal. A Daruma with one eye still to
                  paint is a goal in progress.</li>
              </ul>
            </div>
          </aside>
          <p class="dm-credits">Images: Tsukioka Yoshitoshi, <i>Bodhidharma</i>, 1887 (public domain).
            Hakuin Ekaku, <i>Portrait of Daruma</i>, The Metropolitan Museum of Art (public domain).
            Daruma at Shorinzan Darumaji, Takasaki, by puffyjet,
            <a href="https://creativecommons.org/licenses/by/2.0/" rel="noopener" target="_blank">CC BY 2.0</a>, via Wikimedia Commons.
            Further reading: <a href="https://en.wikipedia.org/wiki/Daruma_doll" rel="noopener" target="_blank">Daruma doll on Wikipedia</a>.</p>
        </div>
      </section>

      <section class="dm-kaizen" id="kaizen">
        <div class="dm-wrap">
          <h2 class="dm-h2">The Daruma holds the goal. Kaizen gets you there.</h2>
          <p class="dm-sub">Kaizen is the Japanese idea that steady, everyday improvement beats the rare big
            overhaul.</p>
          <div class="dm-kaizen-grid">
            <div class="dm-card dm-def">
              <div class="dm-kanji" lang="ja">改善</div>
              <p class="dm-word"><b>kaizen</b> <span>/&#712;ka&#618;.z&#603;n/</span></p>
              <p class="dm-pos"><i>noun &middot; from Japanese</i> kai <i>(change)</i> + zen <i>(good)</i></p>
              <ol>
                <li><b>Change for the better.</b></li>
                <li>Continuous improvement: big results from small changes, made every day by everyone.</li>
              </ol>
            </div>
            <ul class="dm-principles">
              <li>
                <span class="dm-p-icon" aria-hidden="true">{steps_icon}</span>
                <div><h3>Small steps, every day</h3>
                  <p>No big launches or once-a-year resets. A small improvement today, another tomorrow, and
                    they add up.</p></div>
              </li>
              <li>
                <span class="dm-p-icon" aria-hidden="true">{people_icon}</span>
                <div><h3>Everyone improves</h3>
                  <p>It isn&rsquo;t only for managers. Everyone, from the front line to the CEO, spots what
                    could be better and fixes it.</p></div>
              </li>
              <li>
                <span class="dm-p-icon" aria-hidden="true">{loop_icon}</span>
                <div><h3>Question what already works</h3>
                  <p>Good enough is a starting point. Even when things run well, there&rsquo;s a small way
                    to make them better.</p></div>
              </li>
            </ul>
          </div>
          <ol class="dm-history">
            <li><b>1950s</b><span>Japanese manufacturers rebuild after the war. Toyota makes daily, small
              improvement part of how its factories run.</span></li>
            <li><b>1986</b><span>Masaaki Imai&rsquo;s book <i>Kaizen</i> takes the idea to the rest of the
              world.</span></li>
            <li><b>Today</b><span>Kaizen is used everywhere from hospitals to software teams, wherever small
              changes can add up.</span></li>
          </ol>
          <div class="dm-ours">
            <div>
              <h2>Our name comes from <mark>kaizen</mark>.</h2>
              <p>We bring the same idea to client relationships: small, steady improvements to every one of
                them, every day.</p>
            </div>
            <a class="kz-btn kz-btn-yellow dm-pill" href="{p}product/">See how Kaizan works</a>
          </div>
        </div>
      </section>

      <section class="dm-request" id="request">
        <div class="dm-wrap">
          <h2 class="dm-h2">Get your Daruma.</h2>
          <p class="dm-sub">We&rsquo;ll post it to your desk in time to set your goal for the
            new year.</p>
          <div class="dm-request-grid">
            <div class="dm-box">
              <h3>What&rsquo;s in the box</h3>
              <ol class="dm-box-list">{box_html}</ol>
            </div>
            <div class="dm-form-card" id="dm-form-card">
              <form id="dm-form" class="dm-form" novalidate data-mc-json="{E(DARUMA_MC_JSON)}" data-mc-tag="{E(DARUMA_MC_TAG)}" data-mc-honeypot="{E(DARUMA_MC_HONEYPOT)}">
                <h3 class="dm-form-title">Your details</h3>
                {utm_hidden}
                <div class="dm-fields">{fields_you}
                </div>
                <button type="button" class="dm-continue" aria-expanded="false" aria-controls="dm-more">Continue: where should we post it?</button>
                <div class="dm-more" id="dm-more" hidden>
                  <div class="dm-fields">{fields_post}
                  </div>
                  <button type="submit" class="kz-btn kz-btn-yellow dm-pill dm-submit">Send me a Daruma</button>
                  <p class="dm-fine">UK addresses only. One per person, while stocks last. Every request is checked before we post.{closes}</p>
                  <p class="kz-consent">By submitting your details to Kaizan you are showing interest in our product and so we may contact you from time to time about our product and services. You may unsubscribe from these communications at any time. Please review our <a href="https://kaizan.ai/privacy-policy/">Privacy Policy</a> for information on how to unsubscribe and our privacy practices.</p>
                  <p class="dm-form-error" role="alert" hidden></p>
                </div>
              </form>
              <div class="dm-sent" id="dm-sent" hidden tabindex="-1">
                {daruma_svg("dm-doll--sent", left=True)}
                <h3>Thanks for requesting!</h3>
                <p>We&rsquo;ll be in touch shortly.</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section class="dm-share" id="share">
        <div class="dm-wrap dm-share-inner">
          <h2 class="dm-h2">Got yours? Show us your goal.</h2>
          <p class="dm-sub">Post a photo of your Daruma with its first eye coloured in, say what your 2027
            client goal is, and tag it.</p>
          <button type="button" class="dm-tag" data-copy="{E(DARUMA_HASHTAG)}">
            <span>{E(DARUMA_HASHTAG)}</span><small>Copy</small>
          </button>
          <div class="dm-cta dm-cta--center">
            <a class="kz-btn kz-btn-black dm-pill" href="{E(li_url)}" target="_blank" rel="noopener">Post on LinkedIn</a>
          </div>
          <p class="dm-small">Hit your goal? Colour in the second eye and post it again.</p>
        </div>
      </section>
    </main>
    {footer_html(1)}
    '''
    head = (f'<link rel="stylesheet" href="{p}{css}{asset_v(css)}">'
            f'<script defer src="{p}{js}{asset_v(js)}"></script>')
    return page_head('A Daruma for your 2027 client goal', 1,
                     'Request a free Daruma doll for your desk. Set one client goal for 2027, colour in '
                     'the first eye, and the second when you hit it. UK addresses only.',
                     extra_head=head) + body + page_foot()


def render_404() -> str:
    body = f'''
    {nav_html(0)}
    <section class="kz-404">
      <div class="num">404</div>
      <div class="head">That page got distracted by a client.</div>
      <div class="sub">The link you followed isn&rsquo;t here. Try the homepage, or one of the main sections below.</div>
      <div class="kz-flex" style="gap:12px;margin-top:14px;">
        <a class="kz-btn kz-btn-yellow" href="/">Back to home</a>
        <a class="kz-btn kz-btn-ghost" href="product/">Product</a>
        <a class="kz-btn kz-btn-ghost" href="case-studies/">Case studies</a>
        <a class="kz-btn kz-btn-ghost" href="about/">About</a>
      </div>
    </section>
    {footer_html(0)}
    '''
    return page_head('Not found', 0, 'Page not found.') + body + page_foot()


# ─────────────────────────────────────────────────────────────────────
# INTEGRATIONS
# ─────────────────────────────────────────────────────────────────────

# Connector brand marks. Real SVG files live in assets/img/integrations/.
# `kzapi` is the only inline mark (the featured Kaizan API tile - no real brand,
# we draw it ourselves in brand black + yellow).
def _int_img(filename: str, alt: str) -> str:
    return f'<img src="../assets/img/integrations/{filename}" alt="{E(alt)}" loading="lazy">'

INT_LOGOS = {
    'teams':      _int_img('teams.svg',      'Microsoft Teams'),
    'claude':     _int_img('claude.svg',     'Claude'),
    'slack':      _int_img('slack.svg',      'Slack'),
    'hubspot':    _int_img('hubspot.svg',    'HubSpot'),
    'salesforce': _int_img('salesforce.svg', 'Salesforce'),
    'gmeet':      _int_img('gmeet.svg',      'Google Meet'),
    'gdrive':     _int_img('gdrive.svg',     'Google Drive'),
    'monday':     _int_img('monday.svg',     'Monday'),
    'sharepoint': _int_img('sharepoint.svg', 'SharePoint'),
    'zoom':       _int_img('zoom.svg',       'Zoom'),
    'wrike':      _int_img('wrike.svg',      'Wrike'),
    'kzapi': '''<svg viewBox="0 0 48 48" width="44" height="44"><rect x="4" y="4" width="40" height="40" rx="10" fill="#0A0A0A"/><path d="M14 18 l-5 6 l5 6 M34 18 l5 6 l-5 6 M22 32 l4 -16" stroke="#FFB900" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>''',
    'gmail':      _int_img('gmail.svg',      'Gmail'),
    'outlook':    _int_img('outlook.svg',    'Outlook'),
    'jira':       _int_img('jira.svg',       'Jira'),
    'asana':      _int_img('asana.svg',      'Asana'),
    'clickup':    _int_img('clickup.svg',    'ClickUp'),
    'notion':     _int_img('notion.svg',     'Notion'),
}

INT_DATA = [
    dict(k='teams',     name='Microsoft Teams', cat='Conversations', why='Capture meeting transcripts and chat threads automatically.'),
    dict(k='claude',    name='Claude',          cat='Model provider', why='Frontier reasoning powers CARE, briefings and reply drafts.'),
    dict(k='slack',     name='Slack',           cat='Conversations', why='Surface unanswered client messages and route them to an owner.'),
    dict(k='hubspot',   name='HubSpot',         cat='CRM',           why='Two-way sync: deals, contacts, notes, activity, custom properties.'),
    dict(k='salesforce',name='Salesforce',      cat='CRM',           why='Connects to Salesforce and reads existing records; the CARE score stays in Kaizan.'),
    dict(k='gmeet',     name='Google Meet',     cat='Conversations', why='Recordings and transcripts ingested the moment a call ends.'),
    dict(k='gdrive',    name='Google Drive',    cat='Knowledge',     why='Briefs, decks and notes indexed and joined to the right account.'),
    dict(k='monday',    name='Monday',          cat='Delivery',      why='Project status and blockers feed into account health signals.'),
    dict(k='sharepoint',name='SharePoint',      cat='Knowledge',     why='Enterprise document libraries linked to the accounts they support.'),
    dict(k='zoom',      name='Zoom',            cat='Conversations', why='Cloud recordings and transcripts ingested and attributed to accounts.'),
    dict(k='wrike',     name='Wrike',           cat='Delivery',      why='Tasks, milestones and project status join the account timeline.'),
    dict(k='gmail',     name='Gmail',           cat='Conversations', why='Inbound and outbound client email threaded into the account record.'),
    dict(k='outlook',   name='Outlook',         cat='Conversations', why='Microsoft 365 mail and calendar joined to the unified client timeline.'),
    dict(k='jira',      name='Jira',            cat='Delivery',      why='Issues, sprints and release status surfaced as account signals.'),
    dict(k='asana',     name='Asana',           cat='Delivery',      why='Project tasks and milestones feed delivery health for every client.'),
    dict(k='clickup',   name='ClickUp',         cat='Delivery',      why='Workspaces, tasks and docs threaded into the account timeline.'),
    dict(k='notion',    name='Notion',          cat='Knowledge',     why='Workspaces, docs and databases threaded into the right account record.'),
]


def render_integrations() -> str:
    tiles = '\n'.join(
        f'''<div class="kz-int-tile" tabindex="0">
          <div class="front">
            <div class="logo">{INT_LOGOS.get(i["k"], "")}</div>
            <div class="name">{E(i["name"])}</div>
          </div>
          <div class="back">
            <div class="name">{E(i["name"])}</div>
            <div class="cat">{E(i["cat"].upper())}</div>
            <p class="why">{E(i["why"])}</p>
          </div>
        </div>''' for i in INT_DATA
    )

    custom_cards = '\n'.join(
        f'<div class="kz-int-custom-card"><div class="lbl">{E(t)}</div><div class="d">{E(d)}</div></div>'
        for t, d in [
            ('CLIENT INTELLIGENCE', 'Pipe your data warehouse, BI stack and proprietary scoring into the CARE engine to surface signals across client relationships, including client sentiment and stakeholder sentiment, alongside early risks, expansion opportunities, and revenue impact.'),
            ('WORKFLOW AUTOMATION', 'Trigger downstream actions in your delivery, billing and resourcing systems, automating follow-up, capturing next steps, handling routine steps, and cutting the time spent each day on manual work.'),
            ('AUTONOMOUS GROWTH', 'Connect agents to your account-planning, forecasting and outbound playbooks to spot where to grow, guide teams toward the right actions, and help them achieve better outcomes.'),
            ('INTERNAL AI', 'Embed Kaizan inside the AI platforms and copilots your team already uses.'),
        ]
    )

    body = f'''
    {nav_html(1, active='Integrations')}

    <!-- HERO -->
    <section class="kz-section-tight" id="int-hero" style="padding-top:60px;">
      <div class="kz-eyebrow">Integrations</div>
      <h1 class="kz-h1" style="margin-top:18px;max-width:1100px;">
        Connect the tools your client teams use
      </h1>
      <p class="kz-lede" style="margin-top:18px;max-width:760px;">
        Kaizan builds a continuous memory on every client by automatically capturing every meeting,
        message, doc and report. <strong style="color:var(--kz-ink);font-weight:600;">All standard
        integrations are free.</strong>&nbsp;All client and communication data is assigned to the right
        client, the right stakeholders, with the right access rights, giving teams better visibility
        into their clients and the information tied to each relationship. Unify your most precious
        asset for your team and their AI Helpers, improving efficiency and helping them act with confidence.
      </p>
      <div class="kz-int-meta">
        <span><span class="kz-dot"></span> <strong>2-way sync</strong></span>
        <span><span class="kz-dot"></span> <strong>Read &amp; Write</strong></span>
        <span><span class="kz-dot"></span> <strong>OAuth Access</strong></span>
      </div>
    </section>

    <!-- STANDARD GRID -->
    <section class="kz-int-grid-section" id="int-standard">
      <div class="kz-int-grid-head">
        <h2 class="kz-h2 kz-h2-lg">Standard client intelligence software</h2>
      </div>
      <div class="kz-int-grid">{tiles}</div>
    </section>

    <!-- KAIZAN API FEATURED -->
    <section class="kz-int-grid-section" id="int-api">
      <div class="kz-int-grid-head">
        <h2 class="kz-h2 kz-h2-lg">Featured for client success teams</h2>
        <span class="kz-eyebrow">BUILD YOUR OWN</span>
      </div>
      <div class="kz-int-api">
        <div class="logo-large">{INT_LOGOS["kzapi"]}</div>
        <div>
          <div class="kz-eyebrow" style="color:var(--kz-yellow);">BUILD YOUR OWN SOLUTIONS</div>
          <h3 class="head">Kaizan API</h3>
          <p class="lede">Leverage all your unified client intelligence (every meeting, every signal,
            every score) in your own systems, AI tools, and AI agents. SOC 2 logged, two-way sync, scoped per tenant, with a clear
            commitment to secure handling of the client data Kaizan may hold on record.</p>
        </div>
        <div class="actions">
          <a class="kz-btn kz-btn-yellow" style="padding:12px 20px;font-size:14px;white-space:nowrap;" href="/demo/">Talk to us</a>
        </div>
      </div>
      <h3 class="kz-h3 kz-int-api-note">
        Contact Kaizan to understand the full suite of client relationships integrations available.
      </h3>
    </section>

    <!-- CUSTOM INTEGRATIONS -->
    <section class="kz-int-custom">
      <div class="kz-int-custom-card-outer">
        <div class="left">
          <div class="kz-eyebrow">Forward-deployed engineering</div>
          <h2 class="kz-h2 kz-h2-lg" style="margin:12px 0 18px;">
            Custom client service <span class="kz-mark kz-mark-tight">integrations</span>
          </h2>
          <p class="kz-lede" style="max-width:560px;">
            Leverage Kaizan&rsquo;s forward deployed engineers to integrate your AI Helpers and AI tools
            with your internal systems for client service teams and account managers, with a clear focus on
            workflow automation, more client intelligence, and autonomous client growth. These custom
            integrations are purpose-built to support those workflows and make connected data more valuable.
          </p>
          <div class="kz-flex" style="margin-top:26px;">
            <a class="kz-btn kz-btn-yellow" style="padding:14px 22px;font-size:14px;" href="/demo/">Book demo →</a>
          </div>
        </div>
        <div class="right">{custom_cards}</div>
      </div>
    </section>

    <!-- REQUEST CTA -->
    <section class="kz-int-request">
      <div class="card">
        <div>
          <div class="kz-eyebrow" style="color:rgba(10,10,10,.6);">DON&rsquo;T SEE YOUR TOOL?</div>
          <h3 class="head">We&rsquo;ll build it for design partners.</h3>
          <p>If you&rsquo;re an enterprise and your stack includes a tool we don&rsquo;t support yet, tell us - we can support the way your company does its work,
            including needs tied to a specific role or edge cases. We&rsquo;ve shipped two new connectors per quarter
            for the last year, a steady pace sustained over a long period.</p>
        </div>
        <a class="kz-btn kz-btn-black" style="padding:16px 26px;font-size:15px;white-space:nowrap;" href="/demo/">
          Request an integration →
        </a>
      </div>
    </section>

    {footer_html(1)}
    '''
    p = relpath(1)
    int_head = f'<link rel="stylesheet" href="{p}assets/css/integrations.css{asset_v("assets/css/integrations.css")}">'
    ld = ld_script([
        ld_webpage('Kaizan integrations',
                   'Standard integrations for Microsoft Teams, Slack, HubSpot, Salesforce, Google Meet and more, '
                   'plus the Kaizan API and custom client service integrations.',
                   mainEntity={'@id': LD_PAGE + '#integrations'}),
        {'@type': 'ItemList', '@id': LD_PAGE + '#integrations', 'name': 'Kaizan standard integrations',
         'numberOfItems': len(INT_DATA),
         'itemListElement': [{'@type': 'ListItem', 'position': n, 'name': i['name'], 'description': i['why']}
                             for n, i in enumerate(INT_DATA, 1)]},
    ])
    return page_head('Client Tool Integrations: Free Standard Set', 1,
                     'All standard Kaizan integrations are free: Teams, Slack, HubSpot, Salesforce, Google Meet and more '
                     'unify client data, plus the API and custom builds.',
                     extra_head=ld + int_head) + body + page_foot()


# ─────────────────────────────────────────────────────────────────────
# PRICING (quote page: no prices anywhere on the site; every engagement is quoted)
# ─────────────────────────────────────────────────────────────────────

# What each package includes, as on the deal room's pricing page. No figures:
# prices are quoted by the team, so every card ends in a conversation.
PACKAGES = [
    dict(name='1. App and agents', priced='Scoped to your clients', accent='yellow',
         gets=['Every client with AI switched on, cheaper per client as you add more.',
               'Meeting and email assistant, CARE™ scoring, benchmarks against comparable firms.',
               'Agents working 24/7 on each client’s account plan: briefs, follow-ups, alerts, upsell finding.',
               'Portfolio view for leaders, all your connected tools, unlimited users.',
               'Basic Client Memory API and MCP access, standard integrations.',
               'Dedicated Account Manager and a 90-day plan.'],
         moves=['Number of clients you switch AI on for. Prospects and new business are free and don’t count.',
                'Contract length and billing terms.']),
    dict(name='2. Client Memory', priced='Scoped to your access', accent='blue',
         gets=['<strong>Access.</strong> Read endpoints, CARE™ history and moments, MCP, webhooks. Included in every plan.',
               '<strong>Build.</strong> Write-back, admin controls for joiners and leavers, client and competitor news, call mechanics.',
               '<strong>Total.</strong> Benchmark data across comparable firms and bespoke endpoints.'],
         moves=['Call volume above the included limit.',
                'Your agents calling Kaizan’s agents.',
                'API keys are permissioned, so a developer’s key only sees what that developer should.']),
    dict(name='3. Professional services', priced='Scoped to your build', accent='orange',
         gets=['Custom integrations built and maintained by us, for teams without developer time.',
               'Workflow automation into your own systems. Write-back to all your tools.',
               'A forward deployed engineer for a scoped build over three months.'],
         moves=['Scope and days. Fixed price agreed before we start.']),
]


def pricing_section(demo_href: str = '/demo/') -> str:
    """The <section class="kzp"> for /pricing/ and /us/pricing/ (build_us_locale
    swaps it in with the US booking link). Packages only, no price figures."""
    def ul(items):
        return '<ul>' + ''.join(f'<li><span>{i}</span></li>' for i in items) + '</ul>'
    cards = '\n'.join(f'''<div class="kzp-pack kzp-pack-{k['accent']}">
          <h2 class="kzp-pack-name">{E(k['name'])}</h2>
          <p class="kzp-pack-priced">{E(k['priced'])}</p>
          <h3 class="kzp-pack-h">What You Get</h3>
          {ul(k['gets'])}
          <h3 class="kzp-pack-h">What We Scope With You</h3>
          {ul(k['moves'])}
        </div>''' for k in PACKAGES)
    return f'''<section class="kzp">
      <div class="kzp-wrap">
        <h1 class="kzp-h1">Get a Quote</h1>
        <p class="kzp-sub">The app and agents that deliver outcomes on every client. Access to Client Memory for your own tools and agents. And our team when you want something built. Annual subscription with unlimited users. Tell us about your clients and we will send a quote built on your own figures.</p>
        <div class="kzp-badges">
          <span class="kzp-tag">✓ Free 14-day trial on your own data</span>
          <span class="kzp-tag">✓ Unlimited users on every plan</span>
        </div>
        <div class="kzp-packs">{cards}</div>
        <div class="kzp-actions">
          <a class="kzp-btn kzp-btn-primary" href="{demo_href}" target="_blank" rel="noopener">Get a quote</a>
          <a class="kzp-btn kzp-btn-outline" href="/14-day-free-trial/">Start your free trial</a>
        </div>
        <p class="kzp-foot">Every engagement starts with a free 14-day trial. Your quote and business case are prepared on your own figures. Fair use limits apply on storage, API calls and integration volumes.</p>
      </div>
    </section>'''


def us_pricing_section() -> str:
    """/us/pricing/ version of pricing_section, booking through the US demo page."""
    return pricing_section('/us/demo/')


PRICING_DESC = ('Get a quote for Kaizan client success software: app and agents, Client Memory and '
                'professional services, unlimited users, free 14-day trial.')


PRICING_HELPERS = [
    dict(tag='AI ASSISTANT', name='For the Team',
         sub='Joins every meeting, knows every client conversation, drafts what you need and updates your tools, accessed through your LLM of choice.',
         features=['LLM of choice', 'Auto-updates CRM & PM', 'Search all unified data']),
    dict(tag='AI HELPER', name='Client ROI',
         sub='Proactively increase the ROI on every client by turning conversations, emails and project activity into demonstrable value.',
         features=['Auto-built QBR decks', 'Value-gap alerts', 'Renewal risk scoring']),
    dict(tag='AI HELPER', name='Relationships',
         sub='Grow CSAT with proactive recommendations: Kaizan flags weakening relationships before they cost you a renewal.',
         features=['Disengagement flags', 'Stakeholder coverage maps', 'Drafted re-engagement']),
    dict(tag='AI HELPER', name='Expansion',
         sub='Maximise client revenue with continuous market research, drafted outbound, and solutions matched to each client’s stated objectives.',
         features=['Continuous market research', 'Drafted outbound', 'Solutions matched to objectives']),
]


# The ROI calculator is a self-contained widget (scoped #kaizan-roi markup +
# assets/css/roi-calculator.css + assets/js/roi-calculator.js). It shows tier
# prices, so it came off /pricing/ when prices stopped being published; kept
# for reference (its labels are the source for the ROI wording check).
#
# Lead capture is a HubSpot form (EU portal 144688314) rendered into
# #kzroi-hubspot-form by roi-calculator.js. On successful submit, the JS unlocks
# the "Download your breakdown (PDF)" button, which prints a report of the user's
# own numbers (print-to-PDF, no dependency).
ROI_CALCULATOR_SECTION = '''
<section id="kaizan-roi">
  <div class="kzroi-inner">

    <!-- section header -->
    <div class="kzroi-eyebrow">ROI calculator</div>
    <h2 class="kzroi-h2">What Kaizan <span class="hl">returns</span> on the portfolio you run today.</h2>

    <!-- full-width headline result bar -->
    <div class="kzroi-bar">
      <div class="kzroi-bar-top">
        <div>
          <div class="kzroi-bar-label" data-roi="headline-label">Net annual gain with Kaizan</div>
          <div class="kzroi-net-row">
            <span class="kzroi-net" data-roi="net">£0</span>
            <span class="kzroi-net-unit">/ yr</span>
          </div>
          <div class="kzroi-custom-note kzroi-hidden" data-roi="custom-note">before software cost: Enterprise pricing is bespoke</div>
        </div>
        <div class="kzroi-metrics" data-roi="metrics"><!-- metrics injected by JS --></div>
      </div>
      <div class="kzroi-bar-bottom" data-roi="cost-row"><!-- cost row injected by JS --></div>
    </div>

    <!-- proof point -->
    <div class="kzroi-proof">
      <span class="star" aria-hidden="true">★</span>
      <span>Modelled on Kaizan clients seeing <strong>26%+ average revenue growth per client</strong>.</span>
    </div>

    <!-- model toggle (left) + CTAs (right) -->
    <div class="kzroi-controls">
      <div class="kzroi-toggle-wrap">
        <span class="kzroi-toggle-q">How hard should we model it?</span>
        <div class="kzroi-toggle" data-roi="mode-toggle">
          <button type="button" class="kzroi-toggle-btn" data-mode="Conservative">Conservative</button>
          <button type="button" class="kzroi-toggle-btn is-active" data-mode="Expected">Expected</button>
        </div>
      </div>
      <div class="kzroi-actions">
        <button type="button" class="kzroi-leadbtn" data-roi="lead-toggle">Email me the breakdown</button>
        <a href="/demo/" target="_blank" rel="noopener" class="kzroi-pill kzroi-pill-gold in-controls">Book a demo →</a>
      </div>
    </div>

    <!-- lead-capture lives in a modal (see end of section), opened by the
         "Email me the breakdown" buttons. -->

    <!-- two columns: inputs (left) · results (right) -->
    <div class="kzroi-cols">

      <!-- LEFT: portfolio inputs -->
      <div class="kzroi-panel">
        <div class="kzroi-panel-title">Your client portfolio today</div>
        <div class="kzroi-panel-sub">Four things you'll know off the top of your head. We handle the rest.</div>

        <div class="kzroi-num" data-key="totalHeadcount" data-min="150" data-max="10000" data-step="50">
          <label class="kzroi-num-label">Total company headcount</label>
          <div class="kzroi-num-row">
            <button type="button" class="kzroi-step" data-act="dec" aria-label="Decrease Total company headcount">−</button>
            <div class="kzroi-field"><input type="text" inputmode="numeric"></div>
            <button type="button" class="kzroi-step" data-act="inc" aria-label="Increase Total company headcount">+</button>
          </div>
          <div class="kzroi-num-help">Everyone at your company. Kaizan is unlimited users: it supports business needs across finance, ops and leadership at no extra cost.</div>
        </div>

        <div class="kzroi-num" data-key="team" data-min="1" data-max="500" data-step="1">
          <label class="kzroi-num-label">Client delivery team size</label>
          <div class="kzroi-num-row">
            <button type="button" class="kzroi-step" data-act="dec" aria-label="Decrease Client delivery team size">−</button>
            <div class="kzroi-field"><input type="text" inputmode="numeric"></div>
            <button type="button" class="kzroi-step" data-act="inc" aria-label="Increase Client delivery team size">+</button>
          </div>
          <div class="kzroi-num-help">Of your headcount, those who touch client work: account managers, client success, delivery. This is what drives the capacity figure.</div>
        </div>

        <div class="kzroi-num" data-key="clients" data-min="1" data-max="2000" data-step="1">
          <label class="kzroi-num-label">Number of clients</label>
          <div class="kzroi-num-row">
            <button type="button" class="kzroi-step" data-act="dec" aria-label="Decrease Number of clients">−</button>
            <div class="kzroi-field"><input type="text" inputmode="numeric"></div>
            <button type="button" class="kzroi-step" data-act="inc" aria-label="Increase Number of clients">+</button>
          </div>
        </div>

        <div class="kzroi-num" data-key="revPer" data-min="1000" data-max="5000000" data-step="5000">
          <label class="kzroi-num-label">Average annual revenue per client</label>
          <div class="kzroi-num-row">
            <button type="button" class="kzroi-step" data-act="dec" aria-label="Decrease Average annual revenue per client">−</button>
            <div class="kzroi-field"><span class="kzroi-prefix">£</span><input type="text" inputmode="numeric"></div>
            <button type="button" class="kzroi-step" data-act="inc" aria-label="Increase Average annual revenue per client">+</button>
          </div>
          <div class="kzroi-num-help">Your average annual client value across the portfolio.</div>
        </div>

        <div class="kzroi-num" data-key="churn" data-min="1" data-max="60" data-step="1">
          <label class="kzroi-num-label">Typical annual client attrition rate</label>
          <div class="kzroi-num-row">
            <button type="button" class="kzroi-step" data-act="dec" aria-label="Decrease Typical annual client attrition rate">−</button>
            <div class="kzroi-field"><input type="text" inputmode="numeric"><span class="kzroi-suffix">%</span></div>
            <button type="button" class="kzroi-step" data-act="inc" aria-label="Increase Typical annual client attrition rate">+</button>
          </div>
          <div class="kzroi-num-help">The share of client accounts you lose in a typical year.</div>
        </div>

        <div class="kzroi-portfolio-row">
          <span class="kzroi-portfolio-label">Client portfolio value</span>
          <span class="kzroi-portfolio-val"><span data-roi="portfolio">£0</span> <span class="unit">/ yr</span></span>
        </div>

        <details class="kzroi-method">
          <summary>How we calculate this</summary>
          <div class="mbody">
            <p><strong>Retention.</strong> Your attrition × portfolio value is the revenue at risk each year. We credit Kaizan with the share it protects via early CARE signals: <span data-roi="m-churn">45</span>% in <span data-roi="m-mode">Expected</span> mode (saves, scope recovered, cycles extended). We never count more than your actual attrition.</p>
            <p><strong>White space.</strong> Upsell is modelled on an 8% addressable pool of your portfolio, of which we count <span data-roi="m-upsell">60</span>%: opportunities surfaced from clients you already have.</p>
            <p><strong>Capacity.</strong> 9 admin hrs/week per client-facing person (UK companies report ~13 non-billable hrs), of which <span data-roi="m-capacity">60</span>% is handed back, across 46 working weeks. Valued at £30/hr loaded cost: UK client-service salary ~£40k × ~1.3 overhead ÷ 1,725 FTE hrs.</p>
            <p><strong>Satisfaction</strong> is shown directionally and never monetised. <strong>Pricing</strong> is set automatically from your client count so you can compare the return against your needs; users are unlimited.</p>
          </div>
        </details>
      </div>

      <!-- RIGHT: results detail -->
      <div class="kzroi-right">

        <!-- composition card -->
        <div class="kzroi-comp">
          <div class="kzroi-comp-title">Where the <span class="mono" data-roi="gross">£0</span> of annual benefit comes from</div>
          <div class="kzroi-bar-track" data-roi="seg-track"><!-- segments injected by JS --></div>
          <div class="kzroi-legend" data-roi="legend"><!-- legend injected by JS --></div>
        </div>

        <!-- area cards -->
        <div class="kzroi-areas">
          <div class="kzroi-card">
            <div class="kzroi-card-kicker">Retention <span class="agent">· AI Agents</span></div>
            <div class="kzroi-card-fig-wrap"><div class="kzroi-card-fig" data-roi="fig-retained">£0</div></div>
            <div class="kzroi-card-title">Revenue protected from churn</div>
            <div class="kzroi-card-bullets">
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span><span data-roi="at-risk">£0</span> of your portfolio is at risk each year</span></div>
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span>Every conversation scored against CARE: risks flagged before clients go quiet</span></div>
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span>Drafted re-engagement, ready to send</span></div>
            </div>
          </div>

          <div class="kzroi-card">
            <div class="kzroi-card-kicker">White space <span class="agent">· AI Agents</span></div>
            <div class="kzroi-card-fig-wrap"><div class="kzroi-card-fig" data-roi="fig-upsold">£0</div></div>
            <div class="kzroi-card-title">Revenue expanded through upsell</div>
            <div class="kzroi-card-bullets">
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span>Buying signals spotted in every client conversation</span></div>
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span>Continuous research matched to each client's stated objectives</span></div>
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span>The most growth you'll get is from clients you already have</span></div>
            </div>
          </div>

          <div class="kzroi-card">
            <div class="kzroi-card-kicker">Efficiency <span class="agent">· AI Agents</span></div>
            <div class="kzroi-card-fig-wrap"><div class="kzroi-card-fig" data-roi="fig-capacity">£0</div><div class="kzroi-card-sub" data-roi="fig-fte">+0.0 FTE</div></div>
            <div class="kzroi-card-title">Capacity recovered from admin</div>
            <div class="kzroi-card-bullets">
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span><span data-roi="admin-hours">0</span> admin hours sit across your team each year</span></div>
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span>Notes, follow-ups and CRM updates handled automatically through operational features</span></div>
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span>Time goes straight back into client-facing work</span></div>
            </div>
          </div>

          <div class="kzroi-card">
            <div class="kzroi-card-kicker">Satisfaction <span class="agent">· AI Agents</span></div>
            <div class="kzroi-card-fig-wrap">
              <div class="kzroi-card-fig">
                <svg width="68" height="26" viewBox="0 0 68 26" fill="none" aria-label="trending up" style="display:block">
                  <polyline points="2,22 17,15 30,18 46,9 66,3" stroke="#2E6F4E" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"></polyline>
                </svg>
              </div>
              <div class="kzroi-card-sub">NPS tends to climb</div>
            </div>
            <div class="kzroi-card-title">Client satisfaction</div>
            <div class="kzroi-card-bullets">
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span>Every client conversation scored against the CARE framework</span></div>
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span>Risks addressed early, actions never dropped</span></div>
              <div class="kzroi-bullet"><span class="arrow" aria-hidden="true">→</span><span>Directional only: NPS typically rises over the first 1–2 quarters, never counted in the figures above</span></div>
            </div>
          </div>
        </div>

      </div>
    </div>

    <!-- full-width centred footnote -->
    <div class="kzroi-footnote">
      <span data-roi="footnote"><!-- injected by JS --></span>
    </div>

    <!-- closing CTA band -->
    <div class="kzroi-cta-band">
      <h3>See your team and clients, clearly.</h3>
      <p>Take the full breakdown with you (your numbers, the workings, and what comparable Kaizan clients see) or jump straight to a demo.</p>
      <div class="kzroi-cta-actions">
        <a href="/demo/" target="_blank" rel="noopener" class="kzroi-pill kzroi-pill-gold">Book a demo →</a>
        <button type="button" class="kzroi-pill kzroi-pill-ghost" data-roi="lead-toggle-cta">Email me the breakdown</button>
      </div>
    </div>

    <!-- lead-capture modal (opened by the "Email me the breakdown" buttons).
         HubSpot form (EU portal 144688314); on submit the JS swaps to the
         download view. Close via the ×, the backdrop, or Esc. -->
    <div class="kzroi-modal kzroi-hidden" data-roi="modal" role="dialog" aria-modal="true" aria-label="Get your ROI breakdown">
      <div class="kzroi-modal-backdrop" data-roi="modal-close"></div>
      <div class="kzroi-modal-card" role="document">
        <button type="button" class="kzroi-modal-x" data-roi="modal-close" aria-label="Close">×</button>
        <div data-roi="lead-form">
          <div class="kzroi-modal-title">Get your ROI breakdown</div>
          <div class="lf-intro">Your results are yours either way. For the full PDF breakdown (your numbers and the workings) tell us where to send it, then download it here.</div>
          <div id="kzroi-hubspot-form" class="kzroi-hsform"></div>
          <p class="kz-consent">By submitting your details to Kaizan you are showing interest in our product and so we may contact you from time to time about our product and services. You may unsubscribe from these communications at any time. Please review our <a href="https://kaizan.ai/privacy-policy/">Privacy Policy</a> for information on how to unsubscribe and our privacy practices.</p>
        </div>
        <div class="kzroi-leadsent kzroi-hidden" data-roi="lead-sent">
          <div class="ls-msg">Thanks, your breakdown is ready.</div>
          <button type="button" class="kzroi-leadform-submit" data-roi="download">Download your breakdown (PDF) →</button>
        </div>
      </div>
    </div>

  </div>
</section>
'''


def render_pricing() -> str:
    p = relpath(1)
    extra_head = (
        f'<link rel="stylesheet" href="{p}assets/css/pricing.css{asset_v("assets/css/pricing.css")}">'
    )
    body = nav_html(1, active='Get a Quote') + pricing_section() + footer_html(1)
    price_desc = PRICING_DESC
    # No SoftwareApplication here: every engagement is quoted, so there is no offer to mark up.
    price_ld = ld_script([ld_webpage('Pricing', price_desc)],
                         ident='pricing')
    return page_head('Get a Quote for Client Success Software', 1, price_desc,
                     extra_head='<meta name="robots" content="noindex">\n        '
                     + extra_head + '\n        ' + price_ld) + body + page_foot()



# ─────────────────────────────────────────────────────────────────────
# SECURITY (Trust Centre)
# ─────────────────────────────────────────────────────────────────────

SECURITY_DATA = [
    dict(title='Security', tabs=[
        dict(k='accreditations', icon='🏅', label='Accreditations',
             desc='Your trust is imperative to us. Kaizan is SOC 2 certified and an approved integration partner with Microsoft & Google workspaces so you can be sure your company’s data is in good hands. Our Trust Centre provides up to date info on the status of our accreditations.',
             visual='badges'),
        dict(k='protection', icon='🛡', label='Protection',
             desc='AES-256 at rest, TLS 1.2+ in transit, per-tenant encryption keys in AWS KMS. Optional customer-managed keys (BYOK) on Enterprise. Quarterly third-party penetration tests with summaries available under NDA.',
             visual='protection'),
        dict(k='access', icon='🔑', label='Access',
             desc='Engineers do not have routine access to client data. Production access is explicit, time-bounded, logged in an immutable audit trail, and reviewed weekly. SSO + SCIM enforced on Growth and Enterprise plans, with role-based permissions and customer-configurable retention.',
             visual='access'),
    ]),
    dict(title='Privacy', tabs=[
        dict(k='compliance', icon='⚖', label='Compliance',
             desc='Kaizan complies with leading industry standards and regulations, including SOC 2 and UK & EU GDPR. Transfers of personal data to US-based subprocessors are safeguarded under the UK International Data Transfer Agreement and, where the subprocessor is certified, the EU-U.S. Data Privacy Framework. Regular audits and third-party assessments help us maintain and improve our security posture.',
             visual='trust-center'),
        dict(k='policy', icon='📄', label='Policy',
             desc='Plain-English Data Processing Agreement and privacy policy, reviewed quarterly. Material changes are notified to enterprise customers 30 days in advance with the right to object. Standard MNDA turnaround typically under 24 hours.',
             visual='policy'),
        dict(k='consent', icon='👍', label='Consent',
             desc='Granular consent surfaces inside the product. Account managers and clients can review what data Kaizan holds about a relationship and request deletion at any time. Per-meeting opt-outs supported via calendar invite tags.',
             visual='consent'),
    ]),
    dict(title='AI', tabs=[
        dict(k='isolation', icon='🗄', label='Data Isolation',
             desc='Your data is not used for training AI models. We ensure complete isolation of customer data from the data sets used to develop, enhance and deliver our AI capabilities.',
             visual='isolation'),
        dict(k='governance', icon='🧭', label='Model Governance',
             desc='Every model in production is risk-rated, version-controlled and monitored. New models go through pre-launch evaluations covering accuracy, bias, refusal behaviour and prompt-injection resistance. Audit logs of model decisions are retained per your retention policy.',
             visual='governance'),
        dict(k='training', icon='🔑', label='Model Training',
             desc='Kaizan does not aggregate client data to train shared or foundation models. Per-tenant fine-tuning, when explicitly enabled, stays scoped to that tenant and is deleted on contract end. Zero-retention API contracts with OpenAI and Anthropic.',
             visual='training'),
    ]),
]


def security_visual(kind: str) -> str:
    if kind == 'badges':
        return ('<div class="kz-secvis kz-secvis-badges">'
                '<img src="../assets/img/security/Security.png" '
                'alt="SOC 2, ISO 27001, GDPR, CASA Verified, CCPA: security and compliance certifications" '
                'loading="lazy">'
                '</div>')
    if kind == 'protection':
        rows = [('TLS 1.2+', 'Every request, every region'),
                ('AES-256', 'Per-tenant keys in AWS KMS'),
                ('BYOK', 'Customer-managed keys on Enterprise'),
                ('Pen test', 'Quarterly third-party')]
        return ('<div class="kz-secvis kz-secvis-grid">'
                '<div class="lbl">ENCRYPTION · IN TRANSIT &amp; AT REST</div>'
                '<div class="grid">'
                + ''.join(f'<div class="cell"><div class="k">{E(k)}</div><div class="v">{E(v)}</div></div>'
                          for k, v in rows) +
                '</div></div>')
    if kind == 'access':
        rows = [('12:04:18','admin@northwind.com','role.update','kz-care-001 → manager'),
                ('12:04:09','jdoe@hooli.io','session.start','sso · okta'),
                ('12:03:55','sec-bot','access.review','weekly · ok'),
                ('12:03:41','priya@pied-piper.com','export.audit','180 events · csv'),
                ('12:03:22','ops@kaizan.ai','access.granted','ttl 30m · ticket #4218')]
        return ('<div class="kz-secvis kz-secvis-log">'
                '<div class="lbl">AUDIT LOG · LAST 60 SECONDS</div>'
                + ''.join(f'<div class="row"><span class="t">{E(t)}</span>'
                          f'<span class="who">{E(who)}</span>'
                          f'<span class="ev">{E(ev)}</span>'
                          f'<span class="d">{E(d)}</span></div>'
                          for t, who, ev, d in rows) +
                '</div>')
    if kind == 'trust-center':
        cols = [('Risk Profile', [('Data access','Restricted'),('Impact','Moderate'),('RTO','8 hours')]),
                ('Product Security', [('Audit logging','✓'),('Data Privacy','✓'),('Integrations','✓')]),
                ('Reports', [('SOC 2 Type II','PDF'),('Pen test','PDF'),('Questionnaire','PDF')]),
                ('Self-Assessments', [('SIG Lite','✓'),('CAIQ','✓'),('VSA','✓')]),
                ('Data Security', [('Access mon.','✓'),('Backups','✓'),('Erasure','✓')]),
                ('App Security', [('Bot Detection','✓'),('Vuln Mgmt','✓'),('WAF','✓')])]
        return ('<div class="kz-secvis kz-secvis-trust">'
                '<div class="head"><span>KAIZAN · TRUST CENTER</span><span>SHARE · SUBSCRIBE</span></div>'
                '<div class="grid">'
                + ''.join('<div class="card">'
                          f'<div class="t">{E(t)}</div>'
                          + ''.join(f'<div class="r"><span>{E(k)}</span><span class="v">{E(v)}</span></div>'
                                    for k, v in rows) +
                          '</div>' for t, rows in cols)
                + '</div></div>')
    if kind == 'policy':
        rows = [('Data Processing Agreement', 'Standard DPA · MNDA in <24h'),
                ('Privacy Policy', 'Plain English · reviewed quarterly'),
                ('Sub-processor list', '8 vendors · 30-day notice on change'),
                ('Retention', '30 days → 7 years · configurable'),
                ('Right to erasure', 'Self-serve in product · within 30 days')]
        return ('<div class="kz-secvis kz-secvis-policy">'
                '<div class="lbl">POLICY · v4.2 · APR 2026</div>'
                + ''.join(f'<div class="row"><span class="k">{E(k)}</span>'
                          f'<span class="v">{E(v)}</span></div>'
                          for k, v in rows) +
                '</div>')
    if kind == 'consent':
        rows = [('Meeting transcripts', '142 calls · last 12 months', True),
                ('Email threads', '218 threads · last 90 days', True),
                ('CRM signals', 'HubSpot · open + closed deals', True),
                ('Slack channels', 'Excluded by allow-list', False)]
        return ('<div class="kz-secvis kz-secvis-consent">'
                '<div class="lbl">CONSENT · ANYTHING IS POSSIBLE LTD</div>'
                '<div class="card"><div class="title">What Kaizan holds for this client</div>'
                + ''.join('<div class="row">'
                          f'<div><div class="k">{E(k)}</div><div class="v">{E(v)}</div></div>'
                          f'<div class="toggle{" is-on" if on else ""}"></div></div>'
                          for k, v, on in rows) +
                '</div></div>')
    if kind == 'isolation':
        return '''<div class="kz-secvis kz-secvis-iso"><div class="lbl">CUSTOMER DATA · ISOLATED PER TENANT</div>
          <div class="legend">
            <span class="sw" style="background:#A6C8E8;"></span>Tenant A
            <span class="sw" style="background:#FFD580;"></span>Tenant B
            <span class="sw" style="background:#A8E6C0;"></span>Tenant C
            <span class="sw" style="background:#F4A6A6;"></span>Tenant D
            <span class="sw" style="background:#C9A6E8;"></span>Tenant E
          </div>
          <div class="bars">
          ''' + ''.join(
            f'<div class="bar"><div class="seg" style="background:#A6C8E8;height:{40+i*4}%"></div>'
            f'<div class="seg" style="background:#FFD580;height:{20-i}%"></div>'
            f'<div class="seg" style="background:#A8E6C0;height:{15+i}%"></div>'
            f'<div class="seg" style="background:#F4A6A6;height:{10}%"></div>'
            f'<div class="seg" style="background:#C9A6E8;height:{15}%"></div>'
            f'<div class="x">Apr {24+i}</div></div>' for i in range(7)
        ) + '</div></div>'
    if kind == 'governance':
        rows = [('kz-care-summary', 'GPT-4o · zero retention', 'low', '99.4%'),
                ('kz-risk-classifier', 'Claude 3.7 · zero retention', 'low', '97.8%'),
                ('kz-expansion-rank', 'Claude 3.7 · zero retention', 'medium', '94.1%'),
                ('kz-draft-followup', 'GPT-4o · zero retention', 'medium', '92.6%')]
        return ('<div class="kz-secvis kz-secvis-gov">'
                '<div class="lbl">MODELS IN PRODUCTION · RISK-RATED</div>'
                + ''.join(f'<div class="row"><span class="m">{E(m)}</span>'
                          f'<span class="d">{E(d)}</span>'
                          f'<span class="lvl is-{lvl}">{E(lvl.upper())}</span>'
                          f'<span class="acc">{E(acc)}</span></div>'
                          for m, d, lvl, acc in rows) +
                '</div>')
    if kind == 'training':
        return '''<div class="kz-secvis kz-secvis-train">
          <div class="boxes">
            <div class="box">
              <div class="t">YOUR DATA</div>
              <div class="s1">Per-tenant · isolated</div>
              <div class="s2">Encrypted · BYOK optional</div>
            </div>
            <div class="link">
              <div class="cross">×</div>
              <div class="cap">NEVER USED FOR TRAINING</div>
            </div>
            <div class="box">
              <div class="t">FOUNDATION MODELS</div>
              <div class="s1">OpenAI · Anthropic</div>
              <div class="s2">Zero-retention API</div>
            </div>
          </div>
        </div>'''
    return ''


def render_security() -> str:
    sections_html = []
    for sec_idx, sec in enumerate(SECURITY_DATA):
        tabs_html = '\n'.join(
            f'''<button type="button" class="kz-sec-tab{' is-active' if i == 0 else ''}"
              data-sec-tab data-sec-target="sec-{sec_idx}-{t['k']}">
              <span class="ic">{t['icon']}</span>
              <span class="lbl">{E(t['label'])}</span>
              <p class="desc">{E(t['desc'])}</p>
            </button>''' for i, t in enumerate(sec['tabs'])
        )
        visuals_html = '\n'.join(
            f'<div class="kz-sec-visual{" is-active" if i == 0 else ""}" id="sec-{sec_idx}-{t["k"]}">{security_visual(t["visual"])}</div>'
            for i, t in enumerate(sec['tabs'])
        )
        sections_html.append(f'''
        <section class="kz-sec-section" data-sec-group="{sec_idx}">
          <h2 class="kz-h2">{E(sec['title'])}</h2>
          <div class="kz-sec-grid">
            <div class="kz-sec-stage">{visuals_html}</div>
            <div class="kz-sec-tabs">{tabs_html}</div>
          </div>
        </section>''')

    body = f'''
    {nav_html(1, active='Resources')}

    <section class="kz-section-tight" style="padding-top:60px;">
      <div class="kz-eyebrow">Trust Centre · Last reviewed April 2026</div>
      <h1 class="kz-h1" style="margin-top:18px;max-width:1100px;">Your data, in safe hands.</h1>
      <p class="kz-lede" style="margin-top:18px;max-width:780px;">
        Kaizan listens to client conversations. That is a serious responsibility. Below: how we secure
        your data, how we handle privacy, and how we govern the AI behind the product.
      </p>
    </section>

    {''.join(sections_html)}

    <section class="kz-text-center" style="padding:80px 56px;">
      <a class="kz-btn kz-btn-black" style="padding:18px 28px;font-size:16px;" href="https://trust.kaizan.ai/">Visit our Trust Centre →</a>
    </section>

    {footer_html(1)}
    '''
    return page_head('Security & Trust', 1,
                     'How Kaizan secures your data, handles privacy, and governs the AI behind the product.',
                     extra_head=resources_head(1)) + body + page_foot()


# ─────────────────────────────────────────────────────────────────────
# CAREERS
# ─────────────────────────────────────────────────────────────────────

CAREERS_VALUES = [
    ('01', 'High bar, low ego.',
     'We hire slowly. We give feedback directly. We assume good intent and we read carefully before reacting. Nobody wins points for being the loudest in the room.'),
    ('02', 'Make the user better.',
     'Every feature is judged by whether it makes the account manager visibly better at their job. If it just makes them faster at busywork we already disagree with, we cut it.'),
    ('03', 'Ship to ship again.',
     'We ship every week. Small, reversible, instrumented. Big launches are a series of small wins; we do not save up.'),
    ('04', 'Write things down.',
     'We write more than most teams. Specs, decisions, retros, context for new joiners. It is how a fifteen-person team in three time zones stays aligned without meetings.'),
]

CAREERS_BENEFITS = [
    ('Salary', 'Top-of-band for our stage. We pay London market rates regardless of where you live; no geo-discount.'),
    ('Equity', 'Meaningful equity for every full-time role, with a 10-year window to exercise after you leave.'),
    ('Time off', '30 days plus public holidays. Two weeks off in August. Take Fridays in summer if it helps.'),
    ('Remote', 'Remote-first across UK + EU. We meet in person two days a quarter, expensed, somewhere good.'),
    ('Health', 'Private healthcare from day one (UK + EU). Mental health support via Spill.'),
    ('Parental', '20 weeks fully paid for primary, 10 weeks for secondary, regardless of gender or path to parenthood.'),
    ('Learning', '£2,500 a year, no approval needed. Conferences, books, courses, coaching.'),
    ('Kit', 'A new MacBook Pro and a £1,500 home setup budget on day one.'),
]

CAREERS_ROLES = [
    ('Engineering', 'Senior Full-Stack Engineer', 'London or remote (UK+EU)', 'Full-time'),
    ('Engineering', 'Founding ML Engineer', 'London', 'Full-time'),
    ('Engineering', 'Senior Backend Engineer', 'London or remote (UK+EU)', 'Full-time'),
    ('Design', 'Senior Product Designer', 'London or remote (UK+EU)', 'Full-time'),
    ('Product', 'Product Manager · Platform', 'London', 'Full-time'),
    ('Go-to-market', 'Account Executive · Mid-market', 'London', 'Full-time'),
    ('Customer', 'Customer Success Manager', 'London or remote (UK+EU)', 'Full-time'),
    ('Operations', 'Talent Partner', 'London', 'Full-time'),
]

CAREERS_PROCESS = [
    ('1', 'Intro call · 30 min',
     'A two-way conversation with someone on the team you would work with. We tell you the truth about the job; you tell us what you are looking for.'),
    ('2', 'Take-home or live work · 60–90 min',
     'We do not do whiteboard puzzles. The exercise is something close to the actual job. Paid for senior take-homes that go past 90 minutes.'),
    ('3', 'Team day · half-day onsite or remote',
     'You meet three or four people. We work through a real problem together. Lunch on us.'),
    ('4', 'References · we call yours, you call ours',
     'We talk to two or three of your former colleagues. You talk to two of ours. No surprises on either side.'),
    ('5', 'Decision · within 5 working days',
     'We commit to a decision within five working days of the team day. No silent rejections. Detailed feedback on request.'),
]


def render_careers() -> str:
    values_html = '\n'.join(
        f'<div class="kz-careers-value"><div class="num">{E(n)}</div><div class="t">{E(t)}</div><p>{E(d)}</p></div>'
        for n, t, d in CAREERS_VALUES
    )
    roles_html = '\n'.join(
        f'''<a class="kz-careers-role" href="#">
          <div class="team">{E(team)}</div>
          <div class="role">{E(role)}</div>
          <div class="loc">{E(loc)}</div>
          <div class="type">{E(t)}</div>
          <div class="apply">Apply →</div>
        </a>''' for team, role, loc, t in CAREERS_ROLES
    )
    benefits_html = '\n'.join(
        f'<div class="kz-careers-benefit"><div class="k">{E(k)}</div><div class="v">{E(v)}</div></div>'
        for k, v in CAREERS_BENEFITS
    )
    process_html = '\n'.join(
        f'<div class="kz-careers-step"><div class="num">{E(n)}</div><div class="t">{E(t)}</div><p>{E(d)}</p></div>'
        for n, t, d in CAREERS_PROCESS
    )
    stats_html = '\n'.join(
        f'<div class="kz-stat-cell"><div class="num">{E(n)}</div><div class="lbl">{E(l)}</div></div>'
        for n, l in [('15','people'), ('8','open roles'),
                     ('9.4','Glassdoor (anonymous, recent)'),
                     ('£2,500','/yr learning budget')]
    )

    body = f'''
    {nav_html(1)}

    <!-- HERO -->
    <section class="kz-section-tight" style="padding-top:60px;">
      <div class="kz-eyebrow">Careers · 8 open roles · April 2026</div>
      <h1 class="kz-h1 kz-h1-xl" style="margin-top:20px;max-width:1200px;">
        Build the AI account manager <span class="kz-mark">that never sleeps.</span>
      </h1>
      <p class="kz-lede" style="margin-top:28px;max-width:780px;">
        Fifteen people, London + remote across UK and EU, building Client Super Intelligence for
        professional services. Hiring carefully into engineering, design, product and go-to-market.
      </p>
    </section>

    <!-- STATS -->
    <section class="kz-stat-row">{stats_html}</section>

    <!-- FOUNDER NOTE -->
    <section class="kz-careers-note">
      <div class="left">
        <div class="kz-eyebrow">A note from the team</div>
        <div class="title">Why work here<br><span class="sub">From the founders</span></div>
      </div>
      <div class="right">
        <p class="pull">
          [Placeholder. Two or three sentences on why Kaizan is a good place to spend the next four years
          of your life. The kind of work, the kind of people, what you&rsquo;ll get out of it that you
          won&rsquo;t get elsewhere.]
        </p>
        <p>[Body paragraph. Talk about the team you&rsquo;re joining. Their backgrounds, what they were
          doing before, what you&rsquo;ll learn from them. Be specific. Avoid the words &ldquo;rocketship&rdquo;
          and &ldquo;10x&rdquo;.]</p>
        <p>[Second paragraph. The hard parts. What&rsquo;s genuinely difficult about working here. The
          tradeoffs. The stuff you won&rsquo;t say in the interview but will tell a friend after a pint.
          People respect honesty here more than recruiting copy.]</p>
        <div class="signoff">Glen &amp; the team</div>
      </div>
    </section>

    <!-- VALUES -->
    <section class="kz-careers-values">
      <div class="kz-careers-values-grid">
        <div>
          <div class="kz-eyebrow">How we work</div>
          <h2 class="kz-h2" style="margin-top:14px;max-width:280px;">Four operating principles. Read them before you apply.</h2>
        </div>
        <div class="kz-careers-values-cards">{values_html}</div>
      </div>
    </section>

    <!-- OPEN ROLES -->
    <section class="kz-careers-roles">
      <div class="head">
        <div class="kz-eyebrow">Open roles · 8</div>
        <h2 class="kz-h2" style="margin-top:14px;">
          Hiring carefully. One bad hire on a fifteen-person team is a fifteen-percent culture problem.
        </h2>
      </div>
      <div class="kz-careers-table">
        <div class="kz-careers-table-head">
          <div>Team</div><div>Role</div><div>Location</div><div>Type</div><div></div>
        </div>
        {roles_html}
      </div>
      <p class="footer-note">
        Don&rsquo;t see the right role? <a href="mailto:hi@kaizan.ai">hi@kaizan.ai</a>, we always read
        speculative applications from senior operators.
      </p>
    </section>

    <!-- BENEFITS -->
    <section class="kz-careers-benefits">
      <div class="left">
        <div class="kz-eyebrow">What we offer</div>
        <h2 class="kz-h2" style="margin-top:14px;max-width:280px;">The package, in plain English.</h2>
        <p class="kz-mute" style="font-size:14px;margin-top:14px;max-width:280px;line-height:1.6;">
          No fruit bowls. No mandatory fun. Real money, real time off, real autonomy.
        </p>
      </div>
      <div class="right">{benefits_html}</div>
    </section>

    <!-- HIRING PROCESS -->
    <section class="kz-careers-process">
      <div class="kz-eyebrow" style="color:rgba(255,251,240,.6);">Hiring process</div>
      <h2 class="kz-h2" style="font-family:var(--kz-display);font-weight:500;font-size:56px;color:var(--kz-paper);margin:14px 0 36px;max-width:1000px;line-height:1.05;">
        Five steps. About three weeks end-to-end. We tell you where you are after every one.
      </h2>
      <div class="grid">{process_html}</div>
    </section>

    <!-- CTA -->
    <section class="kz-careers-cta">
      <div class="left">
        <div class="kz-eyebrow">Ready</div>
        <h2 class="kz-h1" style="font-size:64px;margin:16px 0 18px;">Have a look at the eight roles.</h2>
        <p class="kz-lede" style="font-size:17px;max-width:620px;">
          Or write to <a href="mailto:hi@kaizan.ai">hi@kaizan.ai</a> and tell us what you would build here.
          We answer every email within five working days.
        </p>
      </div>
      <div class="actions">
        <a class="kz-btn kz-btn-black" style="padding:16px 22px;font-size:15px;" href="#">See all 8 open roles</a>
        <a class="kz-btn kz-btn-ghost" style="padding:16px 22px;font-size:15px;" href="#">Read the team handbook</a>
      </div>
    </section>

    {footer_html(1)}
    '''
    return page_head('Careers', 1,
                     '15 people, London + remote across UK and EU, hiring carefully into engineering, design, product and go-to-market.') + body + page_foot()


# ─────────────────────────────────────────────────────────────────────
# FAQ
# ─────────────────────────────────────────────────────────────────────

FAQ_DATA = [
    ('About Kaizan', [
        ('What is Kaizan?',
         'Kaizan is client success software created for Client Service teams and their AI Agents. It unifies all client data, captures every client meeting, email, message, client interactions and communications, scores the health of each relationship, surfaces risks before they become issues, and drafts the follow-ups, actions, market intelligence updates and expansion plays that account managers spend most of their time doing. Kaizan is used by client-services teams globally obsessed with delivering elite client service.'),
        ('Is Kaizan related to Kaizen, Kizen or Kaizenflow AI?',
         'Kaizan is client success software from Kaizan AI. It is not related to Kaizen (the continuous-improvement method), Kizen (a CRM) or Kaizenflow AI.'),
        ('Who built Kaizan and where is the company based?',
         'Kaizan was founded by Glen Calvert and Pravin Paratey and is headquartered in London, UK.'),
        ('What does the name "Kaizan" mean?',
         'Kaizan is a play on the word kaizen (改善), the Japanese idea of continuous improvement. The product is designed around the same idea: client relationships compound, and small, consistent improvements in how an account manager listens, follows up and reports improve client relationships now and in the future, compounding into materially better retention and expansion outcomes.'),
    ]),
    ('Who Kaizan is for', [
        ('Who is Kaizan designed for?',
         'Kaizan is designed for client-services teams: media agencies, creative agencies, consultancies, and other professional services firms with 150 to 10,000+ employees. The typical buyer is a Managing Director, Head of Client Services, Chief Client Officer, or Head of AI. The typical daily user is an Account Director, Account Manager, or Client Success Manager who owns a portfolio of 6 to 25 client relationships.'),
        ('How big does my team need to be to get value from Kaizan?',
         'Kaizan is built for companies with 150 to 10,000+ employees, and is not designed for smaller firms. Larger companies typically start with 2 to 3 business units in parallel rather than one global rollout.'),
        ('Is Kaizan a CRM replacement?',
         'No. Kaizan is not a CRM and does not aim to replace Salesforce, HubSpot, or Pipedrive. Kaizan sits alongside the CRM, listens to the actual conversations happening with clients, turns that data into structured information, and writes structured outputs (health scores, risks, action items, recap emails, QBR decks, and account activity updates) back into the CRM and the team’s document tools. Kaizan customers keep their CRM as the system of record and use Kaizan as the system of work. It helps teams add context from live client work into the CRM.'),
    ]),
    ('How Kaizan works', [
        ('How does Kaizan listen to client conversations?',
         'Kaizan ingests three sources: meeting transcripts (from Zoom, Google Meet, Microsoft Teams, Gong and Chorus), email threads (from Gmail and Outlook / Microsoft 365), and chat (from Slack and Microsoft Teams chat). Audio is transcribed by a speech-to-text model with speaker diarisation. Text is parsed for participants, topics, commitments, risks, sentiment and questions.'),
        ('What does Kaizan actually output?',
         'Kaizan and its AI Helpers work 24/7 on every client for all users in your company. Providing an AI Assistant for every user to make them more efficient and a health score across four dimensions - Client satisfaction, Activity with stakeholders, Relationship strength, and Expansion opportunities (the CARE model); (2) a live view of risks and opportunities with the underlying evidence cited from real conversations and interactions; (3) drafted follow-up emails, recap notes, system updates and meeting agendas in the account manager’s voice; (4) an army of AI Helpers working to complete tasks for the team as they arise, taking actions such as notes, follow-ups, or notifications only if needed, to improve client ROI, satisfaction and revenue.'),
        ('What is the CARE model?',
         'CARE is Kaizan’s framework for account health and how AI Helpers measure what they need to do on each client, with four pillars. Client satisfaction measures how the client feels about the work, the partnership and the outcomes being delivered. Activity with stakeholders measures account activity through the cadence and quality of touchpoints with stakeholders. Relationship strength measures whether interactions are deepening trust or becoming transactional, from the language used in real conversations. Expansion opportunities measures whether the conditions are right to grow the relationship, and whether the team is acting on them. CARE is a leading indicator: it surfaces signals early, while there is still time to act, with the underlying evidence cited from real conversations.'),
        ('How accurate is Kaizan’s sentiment analysis?',
         'Kaizan’s sentiment model is trained specifically on B2B client-services language, which behaves very differently from consumer reviews or support tickets. Internal benchmarks across 4.1 million scored conversations show 92% agreement with human annotators on a five-point scale (very negative, negative, neutral, positive, very positive). Sentiment is always shown alongside the source quote so account managers can verify the call.'),
        ('How long does it take to set up Kaizan?',
         'Standard onboarding is two weeks. Week one: connect data sources (calendar, email, meeting recorder, CRM) and import the last 90 days of history so health scores are populated on day one. Week two: shadow rollout with one team, calibration of scoring, and team training. Most clients reach full team adoption within 30 days of kickoff.'),
    ]),
    ('Integrations', [
        ('Which tools does Kaizan integrate with?',
         'Kaizan has native integrations with: Salesforce, HubSpot, Pipedrive (CRM); Gmail, Outlook / Microsoft 365 (email); Google Calendar, Microsoft Outlook Calendar (calendar); Zoom, Google Meet, Microsoft Teams, Gong, Chorus, Fireflies, Otter (meetings and recordings); Slack, Microsoft Teams (chat); Google Drive, Notion, Confluence (documents); Linear, Jira, Asana (work tracking). Custom integrations are available via Kaizan’s ingestion API. API and MCP access is available on all plans.'),
        ('Does Kaizan have an API?',
         'Yes. Kaizan offers a REST API for ingesting custom data sources, exporting health scores and risks into internal dashboards, and triggering workflows in other systems. Webhooks are available for real-time events (new risk detected, health score change, meeting transcript ready).'),
    ]),
    ('Quotes and Contracts', [
        ('How do I get a quote for Kaizan?',
         'There are no limits to the number of seats or users. What each package includes is at kaizan.ai/pricing, and the team sends a quote built on your own figures.'),
        ('Is there a free trial?',
         'Yes. Every engagement starts with a free 14-day trial on your own client data, with no card required and no commitment, so you can assess the ROI and value received.'),
        ('What is the typical contract length?',
         'Contracts are annual (12 months), with quarterly business reviews. Multi-year contracts (24 and 36 months) are common for enterprise clients. There is no month-to-month option.'),
    ]),
    ('Outcomes and benchmarks', [
        ('What kind of results do Kaizan clients see?',
         'Account managers report saving an average of 3.2 hours per week on reporting and follow-up work. Quarterly business review preparation drops from a typical 4 to 6 hours per account to 30 to 60 minutes. Client satisfaction scores (CSAT) typically move 12 to 20 points within the first two quarters of rollout.'),
        ('What does a successful Kaizan rollout look like in the first 90 days?',
         'Day 1–14: integrations connected, last 90 days of history backfilled, CARE scores live for every account. Day 15–45: account managers using drafted recaps and follow-ups daily; first risks caught and saved, with AI Helpers taking actions automatically on follow-ups. Day 46–90: first QBR cycle run inside Kaizan; usage benchmarks and account-level outcomes, including engagement growth, reviewed with the Kaizan customer success team and a written 90-day report delivered.'),
    ]),
    ('Comparisons', [
        ('How is Kaizan different from a generic AI note-taker like Otter, Fireflies, or Granola?',
         'AI note-takers transcribe meetings and write meeting notes. Kaizan does not stop there. It connects every meeting, email and message for an account, scores relationship health, predicts churn and expansion risk, and writes the account-level artefacts (QBR decks, weekly client recaps, save plans). Note-takers solve the meeting; Kaizan solves the account.'),
        ('How is Kaizan different from building this on top of ChatGPT or Claude internally?',
         'A general-purpose LLM does not have access to your client conversations, does not understand client-services-specific signals (CARE health, coverage gaps, expansion language), does not maintain stateful health scores over time, is not SOC 2 Type II certified for processing client data, and does not come with the integrations, redaction pipeline, and per-account memory Kaizan provides out of the box. Several Kaizan clients evaluated building internally and chose Kaizan to reach production faster and with stronger compliance.'),
    ]),
    ('Working with Kaizan', [
        ('How do I book a demo?',
         'Demos can be booked at kaizan.ai/demo. The standard demo is 30 minutes and covers a live walkthrough on a sample account, the CARE health model and the redaction pipeline. For teams over 100 seats, a tailored demo using anonymised data from your own meeting recorder can be arranged.'),
        ('Is Kaizan hiring?',
         'Yes. Kaizan is hiring engineers, designers, GTM and customer success roles, primarily in London and remote across UK and EU time zones. To express interest, email hello@kaizan.ai. The team is fifteen people as of 2026 and intentionally hiring slowly to preserve quality of work and culture.'),
        ('How can journalists or researchers contact Kaizan?',
         'Press and research enquiries should go to press@kaizan.ai. The team responds within two working days and can provide product screenshots, data on the CARE benchmarks (anonymised), and access to client references on request.'),
    ]),
]


def faq_anchor(s: str) -> str:
    """Slugify a section name to a URL fragment."""
    import re as _re
    return _re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


def render_faq() -> str:
    toc_html = '\n'.join(
        f'<li><span class="num">{i+1:02d}</span>'
        f'<a href="#{faq_anchor(name)}">{E(name)}</a></li>'
        for i, (name, qs) in enumerate(FAQ_DATA)
    )
    sections_html = []
    for i, (name, qs) in enumerate(FAQ_DATA):
        items_html = '\n'.join(
            f'''<details class="kz-faq-item">
              <summary>
                <h3>{E(q)}</h3>
                <span class="ic" aria-hidden="true">+</span>
              </summary>
              <p>{E(a)}</p>
            </details>''' for q, a in qs
        )
        sections_html.append(f'''
        <section id="{faq_anchor(name)}" class="kz-faq-section">
          <div class="head">
            <span class="num">{i+1:02d}</span>
            <h2 class="kz-h2" style="font-size:22px;font-weight:600;letter-spacing:-0.01em;">{E(name)}</h2>
          </div>
          {items_html}
        </section>''')

    body = f'''
    {nav_html(1, active='Resources')}

    <section class="kz-section-tight" style="padding-top:60px;border-bottom:1px solid var(--kz-line);">
      <div class="kz-eyebrow">FAQ</div>
      <h1 class="kz-h1" style="margin-top:18px;max-width:1100px;">Frequently asked questions about Kaizan.</h1>
    </section>

    <section class="kz-faq-toc">
      <div class="kz-eyebrow" style="margin-bottom:14px;">On this page</div>
      <ol>{toc_html}</ol>
    </section>

    <section class="kz-faq-body">
      <aside class="kz-faq-aside">
        <div class="kz-eyebrow" style="margin-bottom:10px;">Reading this page</div>
        <p>Every answer is written to stand alone. Quote any single question and answer freely.</p>
      </aside>
      <div class="kz-faq-content">
        {''.join(sections_html)}

        <!-- Closing CTA -->
        <div class="kz-faq-closing">
          <div class="kz-eyebrow" style="color:rgba(255,251,240,.6);">Still curious</div>
          <h3>Talk to a human at Kaizan.</h3>
          <p>Email <a href="mailto:hello@kaizan.ai" style="color:var(--kz-yellow);">hello@kaizan.ai</a>
            or book a 30-minute demo. We answer every enquiry within two working days.</p>
          <div class="kz-flex">
            <a class="kz-btn kz-btn-yellow" href="/demo/">Book a demo</a>
            <a class="kz-btn kz-btn-ghost-light" href="../blog/">Read our insights</a>
          </div>
        </div>
      </div>
    </section>

    {footer_html(1)}
    '''
    ld = ld_script([
        ld_webpage('Frequently asked questions about Kaizan',
                   'Plain-text answers about Kaizan: what it is, how it works, integrations, quotes and contracts, '
                   'outcomes, comparisons and working with the team.',
                   kind='FAQPage',
                   mainEntity=ld_faq_entities([qa for _, qs in FAQ_DATA for qa in qs])),
    ])
    return page_head('Kaizan FAQs: Quotes, Integrations, Setup', 1,
                     'Answers on what Kaizan is, how it works, integrations, the free 14-day trial, quotes and annual '
                     'contracts, outcomes, comparisons and how to work with us.',
                     extra_head=ld + '\n        ' + resources_head(1)) + body + page_foot()


# ─────────────────────────────────────────────────────────────────────
# CLIENT SERVICE HALL OF FAME - Kaizan Award winners, in their own words.
# /hall-of-fame/ lists the winners; each gets a profile at /hall-of-fame/<slug>/.
# Add a winner by appending to HALL_OF_FAME. Only answered questions go in
# `qa`; an answer is a string (paragraphs split on blank lines) or a list
# (rendered as numbered cards). `photo` is a file in assets/img/people/
# (None shows initials).
# Winners who haven't answered yet go in with quote=None and qa=[]: their
# card shows just a link to their numbers (quotes get the space), and their
# profile leads with the stats and says the answers are on the way.
HALL_OF_FAME = [
    dict(
        slug='gaetan-staples',
        name='Gaetan Staples',
        role='Account Director',
        company='Gravity Global',
        logo='gravity-global.svg',   # in assets/img/clients/; shown in place of the company name
        photo='gaetan-staples.jpg',
        award='Client Champion',
        month='September 2026',
        citation='Puts their clients first and makes them feel looked after: '
                 'they devote their time to their clients.',
        calls=70,
        # Top 3 stats from the award card: (label, value, unit/sub-label, market standing).
        stats=[
            ('Post-call follow-up speed', '1h', '', 'Top 5%'),
            ('High-sentiment moments', '61', '', 'Top 5%'),
            ('Strategy and planning calls', '23', '', 'Top 10%'),
        ],
        quote='I hate not knowing whether someone has seen my requests, '
              'so I imagine my clients feel the same.',
        qa=[
            ("What's your rule for following up with a client? You were recognised for fast follow-ups.",
             "It's not always possible to follow up with a client immediately with an answer or "
             "deliverable they request. But what you can do is acknowledge it, reassure them that "
             "you've seen it and that you'll get back to them by a certain time or date. I hate not "
             "knowing whether someone has seen my requests, so I imagine my clients feel the same. "
             "Putting a dedicated block in my calendar to action that request ensures I get to it by "
             "the agreed deadline."),
            ('What do you do before every client meeting that most people skip?',
             'It may sound overkill, but I have a pre-thought or written answer to every question I '
             'anticipate the client will ask depending on any given agenda.'),
            ('3 pieces of advice for someone starting out in account management?',
             ['Communication to your colleagues is as important, if not more, than with your client.',
              "Don't be afraid to tell your clients you don't know the answer. You're not expected to "
              "be an expert in all areas of marketing - that's what your practice area specialist "
              "colleagues are for. Lean on them.",
              'Ensure you have a written audit trail of notes, actions, requests - internally and '
              'externally. You never know when you might need to refer back to it (fortunately, '
              'Kaizan pretty much does this for you if present on a call).']),
            ("What's the biggest mistake an account manager can make?",
             "Not communicate - internally or externally. If something is going to be delayed, let "
             "the client know as soon as possible. 9/10 times it won't be an issue - clients are "
             "(usually) understanding. A late delivery that you were aware of but had not been "
             "communicated to the client is unacceptable. Put yourselves in their shoes and imagine "
             "how you'd feel."),
            ('What does a great account director do that nobody teaches?',
             'I believe a good AD can read the room and tell if a client, colleague or even a '
             'supplier is happy or not. The skill is being able to notice it, address it and resolve '
             'it before it escalates.'),
            ('How has AI changed the way you run your accounts?',
             "I'm able to be more present in client meetings because I know it's recorded and "
             "actions are being noted. It allows me to listen better and offer more value during "
             "the meeting."),
            ('What would you miss most if Kaizan disappeared tomorrow?',
             'Knowing that Kaizan has my back if I miss anything in any client meetings!'),
        ],
    ),
    dict(
        slug='stephanie-pereira',
        name='Stephanie Pereira',
        role='Customer Success Manager',
        company='SearchLab',
        logo='searchlab.png',
        photo='stephanie-pereira.jpg',
        award='Account Excellence',
        month='September 2026',
        citation='Builds warm, lasting client relationships by proactively reaching out and '
                 'building multithreaded accounts.',
        calls=39,
        stats=[
            ('Proactivity', '54.8%', 'of threads and meetings started by her', 'Top 5%'),
            ('Post-call follow-up speed', '29', 'min', 'Top 5%'),
            ('High-sentiment moments', '69', '', 'Top 5%'),
        ],
        quote='Being a true partner means replying with the speed and dedication of an '
              'internal teammate.',
        qa=[
            ('How did you end up in client service, and what keeps you in it?',
             "I'm relatively new to having 'Customer Success' in my official title, but I've "
             "actually spent the last five-plus years doing that type of work from the SEM side. "
             "When our company officially formed a CS department in July, I decided to hesitantly "
             "take the leap. I was a little nervous at first about dealing with tough escalations, "
             "but it's been a really positive experience so far. My favorite part of the job is "
             "partnering with clients to solve problems and brainstorm strategy."),
            ("What's the client moment you're proudest of at SearchLab?",
             'Nothing is more rewarding than watching a client scale and succeed. A highlight of '
             'my career was partnering with a brand-new dealership and helping guide their growth. '
             'Within just a few years, they became one of the top-performing Subaru dealerships '
             'in the country.'),
            ("You won Account Excellence for being proactive and keeping clients connected. "
             "What's one small thing you do that makes clients feel genuinely looked after?",
             'I make it a point to be exceptionally responsive. Clients want to feel heard and '
             'know that you genuinely understand their goals. For me, being a true partner means '
             'replying with the speed and dedication of an internal teammate.'),
            ('Tell us about a time you reached out before a client raised a problem. What made '
             'you pick up on it, and what happened next?',
             "It's hard to pinpoint a specific instance, but throughout my client-facing SEM role, "
             "I made a habit of checking campaign metrics daily, allowing me to spot downward "
             "trends early and optimize campaigns to protect and improve results."),
            ("How do you keep a client's confidence when the results aren't what they expected?",
             "I always assure clients that our team is actively on the case, and I stay closely "
             "attached until the issue is fully solved. Keeping the lines of communication open is "
             "key. I share updates as soon as I get them so clients know they're always a top "
             "priority."),
            ('Where could AI make the biggest difference to how account managers look after '
             'their clients?',
             'I see huge potential in using AI to handle repetitive administrative work, like '
             'turning client requests into clear task lists and drafting meeting recaps. '
             'Automating those daily tasks would save hours and keep follow-ups fast and accurate.'),
            ('How do you build a relationship with the decision-maker without making your '
             'day-to-day contact feel sidelined?',
             "I'm fortunate that most of my day-to-day contacts are the key decision-makers. "
             "Whenever that isn't the case, I make sure to send weekly recap emails so they stay "
             "completely in the loop on our progress and upcoming priorities."),
            ('Where do you draw the line between being responsive and feeling like you have to '
             'be available all the time?',
             "I always send a quick confirmation of receipt, even a simple 'Got it, thank you' "
             "goes a long way. If the request is complex, I'm upfront that I'm reviewing it and "
             "will get back to them soon. It lets the client know they've been heard while buying "
             "me the time I need to put together the right answer."),
            ('What are your 3 pieces of advice for someone starting out in client service at an '
             'agency?',
             ["Care genuinely about your clients and treat their business like it's yours, "
              "that's where real trust begins.",
              "Back that up by actually delivering, because promises don't mean much without "
              "results.",
              "Above all, be honest. We're all human, and if something goes wrong, just own it "
              "right away. Clients will trust you much more when you're candid than if you try "
              "to spin the truth."]),
            ("What's one piece of account-management advice you disagree with, and why?",
             "The advice I disagree with is “The customer is always right and never say "
             "‘no’ to a client.” If you just blindly say yes to everything, you're "
             "not acting like a partner, you're just an order taker. Treating a client's business "
             "like your own means caring enough about their bottom line to be completely honest "
             "with them. Especially in SEM and Customer Success, clients often react to a slow "
             "week or a short-term panic by making drastic changes. If I just roll over and say "
             "yes to make them happy in the moment, their performance will tank, and at the end "
             "of the day, that falls on us. A true partner isn't afraid to push back with real "
             "data and say, “I hear what you're trying to do, but here's why that move will "
             "actually hurt your numbers, and here's what we should do instead.”"),
            ('How has AI changed the way you look after your clients, and what do you still '
             'prefer to handle yourself?',
             "Right now, I mostly use AI to turn my rough notes into clean, visual slide decks. "
             "It's been a game-changer for translating complex data into something clients "
             "actually understand, and it gives our meetings structure. While we use Kaizan for "
             "overall meeting recordings, I still take my own notes to capture the deeper context. "
             "AI reliably records the conversation, but it can miss the tone, underlying "
             "priorities, and emotional weight of a client's concerns, things that are critical "
             "for genuine partnership."),
            ('What would you miss most if Kaizan disappeared tomorrow?',
             'I would definitely miss having it for recap summaries and documentation. Having all '
             'my meetings recorded in one place makes it so easy to look back, double-check '
             'details, and stay completely organized.'),
        ],
    ),
    dict(
        slug='dayna-nichols',
        name='Dayna Nichols',
        role='Performance Marketing Specialist',
        company='Scale',
        logo='scale.png',
        logo_scale=1.6,
        photo='dayna-nichols.jpg',
        award='Growth Leader',
        month='September 2026',
        citation='Steers calls toward new opportunities by constantly leading with expansion and '
                 'building advocacy in the relationship.',
        calls=40,
        stats=[
            ('Expansion and growth focus', '28.7%', 'of call time', 'Top 5%'),
            ('High-sentiment moments', '43', '', 'Top 10%'),
            ('Proactivity', '24.3%', 'of threads and meetings started by her', 'Top 15%'),
        ],
        quote='Clients should never be able to tell when I’m busy.',
        qa=[
            ('How did you end up in client service, and what keeps you in it?',
             'I started out in retail, which is where I discovered how much I enjoy working with '
             'people and building relationships. That led me into client service, and what keeps '
             'me here is the variety. Marketing is always changing, so I get to keep learning and '
             'growing alongside my clients.'),
            ("What's the client moment you're proudest of?",
             "One of my proudest moments was with G-Star RAW, when we exceeded our affiliate "
             "revenue target by 15%. It was a real team effort with the client, and seeing the "
             "results of the work we'd put in together made it especially rewarding."),
            ('You were recognised for growing your accounts. How do you spot opportunities to '
             'expand a client relationship?',
             "I plan marketing campaigns well in advance and run regular program checks, which "
             "helps me see where there's room to grow. Marketing is always changing, so there's "
             "always something new to try. That's part of the fun: growth means trying new things "
             "and expanding alongside the client."),
            ('What do you do before every client meeting that most people skip?',
             'I review my notes from the previous meeting and update the call agenda with any new '
             'information and the key points we discussed last time, so we pick up exactly where '
             'we left off.'),
            ('How do you make a client feel looked after when things get busy?',
             "During my busiest seasons, I make sure communication never slips. I keep my weekly "
             "calls consistent, stay on top of my notes, and follow up quickly, even if it's just "
             "to let a client know I'm working on something. Tools like Kaizan help me keep track "
             "of every detail, so nothing gets missed when my schedule is full. Clients should "
             "never be able to tell when I'm busy."),
            ('How do you protect time for strategy and planning with clients?',
             "Kaizan is a big part of it. I use it to create pre- and post-meeting briefs, and it "
             "helps me better understand my clients' behaviors, which makes my strategic planning "
             "much sharper."),
            ('3 pieces of advice for someone starting out in account management?',
             ['Take the time to really get to know your client and their account.',
              'Always listen, more than you think you need to.',
              'Stay flexible, because plans change and the best account managers adapt with them.']),
            ("What's the biggest mistake an account manager can make?",
             "Missing the small details. If you miss a comment or forget something a client "
             "raised, it can look like you don't have their best interests at heart, even when "
             "you do."),
            ("What's the earliest sign a client relationship is going cold?",
             "When client calls become quick and short on updates. Weekly meetings should always "
             "involve a real conversation; that's what keeps a relationship from going cold."),
            ('What does a great account manager do that nobody teaches?',
             "They listen. It sounds simple, but it's easy to get so wrapped up in your own plan "
             "that you miss a detail, or miss what the client is actually trying to achieve."),
            ('How has AI changed the way you run your accounts?',
             "In a number of ways, but one of my favorites is translation in call notes. Some of "
             "my clients are based in China, and the language barrier could easily cause problems. "
             "With translated notes, it never gets in the way. I can run my accounts confidently "
             "without worrying about missing a comment, note, or concern."),
            ('What would you miss most if Kaizan disappeared tomorrow?',
             "Being able to focus fully on my calls instead of pausing to take notes. Who doesn't "
             "love convenience?"),
        ],
    ),
    dict(
        slug='tian-richards',
        name='Tian Richards',
        role='Associate Director',
        company='Transmission',
        logo='transmission-colour.png',
        photo='tian-richards.jpg',
        award='Trusted Partner',
        month='September 2026',
        citation='Clients turn to them for strategic guidance. They collaborate and consult by '
                 'leading deep, strategic conversations.',
        calls=85,
        stats=[
            ('High-sentiment moments', '63', '', 'Top 5%'),
            ('Client-facing time', '88.0%', '', 'Top 5%'),
            ('Stakeholder breadth', '18', 'contacts per account', 'Top 5%'),
        ],
        quote=None,   # no Q&A answers yet
        qa=[],
    ),
    dict(
        slug='leo-berggren',
        name='Leo Berggren',
        role='Client Development Manager',
        company='Tradedoubler',
        logo='tradedoubler.png',
        logo_scale=0.7,   # wordmark fills its file edge to edge
        photo='leo-berggren.jpg',
        award='Growth Leader',
        month='October 2026',
        citation='Steers calls toward new opportunities by constantly leading with expansion and '
                 'building advocacy in the relationship.',
        calls=12,
        stats=[
            ('Expansion and growth focus', '24%', 'of call time', 'Top 5%'),
            ('Balanced conversations', '60%', 'of calls', 'Top 5%'),
            ('Proactivity', '28%', 'of threads and meetings started by him', 'Top 10%'),
        ],
        quote='Sometimes the best thing to do is nothing and just listen.',
        qa=[
            ('How did you end up in client service, and what keeps you in it?',
             'I love the relationships you build in this industry. Meeting new people and '
             'developing meaningful connections is one of the most rewarding parts of client '
             'service.'),
            ("What's the client moment you're proudest of?",
             'Hard to choose one, but a highlight is always seeing an advertiser performing well '
             'once they get going with Tradedoubler, and getting positive feedback!'),
            ('What tells you a client is ready to talk about doing more?',
             "Once you know the client's needs and demands, you can understand what really fits "
             "for them. There is no exact moment, but if you know your client well you always "
             "have a chance of creating more opportunities."),
            ('How do you bring up a new idea without it feeling like a sales pitch?',
             'I most often bring it up as a soft subject in meetings, so they can learn a bit more '
             'about the opportunity before I present it in more depth.'),
            ('How do you balance listening with sharing your own ideas on a call?',
             "Nothing I've really thought about! Most of my calls flow naturally, and we both "
             "share our ideas about how we can thrive. Keeping to a monologue and presenting "
             "ideas can easily be counterproductive."),
            ("What's the smallest thing a client said that led to a bigger opportunity?",
             'That they are happy with the partnership. If the client is happy, we are happy! '
             'That often leads to more openness to new opportunities.'),
            ('How do new relationships inside a client help you find room to grow?',
             'Building new relationships gives me fresh perspectives and helps uncover new ways '
             'to support the client and grow together.'),
            ('How do you turn a happy client into someone who champions your work internally?',
             'Make them feel valued and understand what they are trying to achieve. Sometimes '
             'the best thing to do is nothing and just listen 😉'),
            ('When is trying to grow an account the wrong move?',
             'In affiliate, never. Scaling the overall sales and volume is always the best way '
             'forward!'),
            ('What are your 3 pieces of advice for someone starting out in account management?',
             ['Listen and learn.',
              'Always aim to understand the client and work towards their KPIs.',
              'Most importantly, just be yourself!']),
            ("What's one piece of client service advice you disagree with, and why?",
             "“The client is always right.” Good client service means listening carefully, "
             "but also using your expertise to challenge assumptions and recommend the best "
             "solution."),
            ('How has AI changed the way you spot opportunities in your accounts?',
             "There have been so many changes in the world of AI in such a short time. A tool "
             "like Kaizan has helped me keep track of tasks and follow up on the opportunities "
             "I have ongoing."),
        ],
    ),
    dict(
        slug='lauren-harris',
        name='Lauren Harris',
        role='Client Growth Director',
        company='Marketing Architects',
        logo='marketing-architects.png',
        photo='lauren-harris.jpg',
        award='Client Champion',
        month='October 2026',
        citation='Puts their clients first and makes them feel looked after: '
                 'they devote their time to their clients.',
        calls=45,
        stats=[
            ('Post-call follow-up speed', '1h 6m', '', 'Top 5%'),
            ('Reply consistency', '0.21', 'across accounts (lower is better)', 'Top 5%'),
            ('Strategy and planning calls', '24', '', 'Top 10%'),
        ],
        quote=None,   # no Q&A answers yet
        qa=[],
    ),
    dict(
        slug='megan-jagger',
        name='Megan Jagger',
        role='Account Manager',
        company='Anything is Possible',
        logo='anything-is-possible.png',
        logo_scale=1.25,
        photo='megan-jagger.jpg',
        award='Account Excellence',
        month='October 2026',
        citation='Builds warm, lasting client relationships by proactively reaching out and '
                 'building multithreaded accounts.',
        calls=51,
        stats=[
            ('Proactivity', '37%', 'of threads and meetings started by her', 'Top 5%'),
            ('New stakeholder contacts', '12', '', 'Top 5%'),
            ('Client-facing time', '72%', '', 'Top 15%'),
        ],
        quote="It just feels good to be ahead, right? No one likes being chased.",
        qa=[
            ('How did you end up in client service, and what keeps you in it?',
             "I sort of fell into it whilst looking for a job post graduating, which was in "
             "2020, obviously a difficult time to start work. I wasn't really aware of what "
             "the job was but knew I was an organized, people orientated person."),
            ("What's the client moment you're proudest of?",
             "It's a small goal for many people but when one of my smaller university clients "
             "hit their 100 students. We worked hard together for over 5 years watching the "
             "small numbers tick up whilst the university grew and developed in its infancy. "
             "With universities I'm often talking in the thousands but this university it was "
             "so huge to get 100 students and I felt super invested and had been on a real "
             "journey with them."),
            ('What does a really well-run account look like to you?',
             "Everyone has their tasks they're accountable for, there's visibility for everyone "
             "in the team client and agency side for what's being worked on by who and everyone "
             "has a level of pride in their work to reach the shared goal."),
            ('Why does reaching out first matter, rather than waiting for the client to come to you?',
             "It just feels good to be ahead, right? No one likes being chased and it's also "
             "nice for clients to know you're invested and even thinking ahead of them at times!"),
            ("How do you build relationships beyond your main contact without stepping on anyone's toes?",
             "Find common ground, at the end of the day we're all people doing our jobs and "
             "whilst it's important to build relationships with key senior contacts I see just "
             "as much value having relationships with all people across the team and show you "
             "appreciate their work, maybe I'm just a typical non-hierarchical Gen Z."),
            ("What's the best way to get introduced to new people at a client?",
             'In a more social, laid back setting is always nice, like a coffee or lunch.'),
            ('How do you protect your time with clients when everything else is competing for it?',
             "Timesheeting and blocking is always a good way to do it but also just accepting "
             "sometimes some clients will be far more busy and take your time but making sure "
             "you give that time to your other clients when you have capacity."),
            ('How do you build a relationship with a senior decision-maker you rarely see?',
             "Trying to keep consistent touch points and small regular check ins so you don't "
             "become a stranger."),
            ("What's one habit that keeps your accounts healthy month after month?",
             'Status sheets and task tracking, just makes it so much easier for everyone on the '
             'team to have oversight and not have to chase each other.'),
            ('What are your 3 pieces of advice for someone starting out in account management?',
             ["You can't fix everything all at once.",
              'Be yourself.',
              "Trust your knowledge, that's why people have an agency to help them!"]),
            ("What's one piece of client service advice you disagree with, and why?",
             "“Your rest time is not sacred.” Take that lunch break, finish on time. You never "
             "get that time back."),
            ('How has AI changed the way you manage your accounts?',
             'AI notes make my follow up way more accurate and allow me to be more engaged in '
             'the call and not making notes or having to rewrite notes after a meeting.'),
        ],
    ),
    dict(
        slug='katie-patterson',
        name='Katie Patterson',
        role='Business Director',
        company='Transmission',
        logo='transmission-colour.png',
        photo='katie-patterson.jpg',
        award='Trusted Partner',
        month='October 2026',
        citation='Clients turn to them for strategic guidance. They collaborate and consult by '
                 'leading deep, strategic conversations.',
        calls=36,
        stats=[
            ('High-sentiment moments', '61', '', 'Top 5%'),
            ('Depth of strategy calls', '53%', 'of the conversation on strategy calls', 'Top 5%'),
            ('Strategy and planning calls', '18', '', 'Top 15%'),
        ],
        quote=None,   # no Q&A answers yet
        qa=[],
    ),
    dict(
        slug='kirsten-albright',
        name='Kirsten Albright',
        role='Senior Account Director',
        company='Marketing Architects',
        logo='marketing-architects.png',
        photo='kirsten-albright.jpg',
        award='Client Champion',
        month='November 2026',
        citation='Puts their clients first and makes them feel looked after: '
                 'they devote their time to their clients.',
        calls=24,
        stats=[
            ('Post-call follow-up speed', '1h 24m', 'median, on 17 of 24 calls', 'Top 10%'),
            ('Response consistency', '4', 'accounts, all with the same fast replies', 'Top 11%'),
            ('Median reply speed', '8', 'min', 'Top 15%'),
        ],
        quote=None,   # no Q&A answers yet
        qa=[],
    ),
    dict(
        slug='rayshena-vijendran',
        name='Rayshena Vijendran',
        role='Senior Associate, Client Services',
        company='Other',
        logo='other.png',
        photo='rayshena-vijendran.jpg',
        award='Account Excellence',
        month='November 2026',
        citation='Builds warm, lasting client relationships by proactively reaching out and '
                 'building multithreaded accounts.',
        calls=22,
        stats=[
            ('Stakeholder breadth', '19', 'contacts per account', 'Top 5%'),
            ('Proactivity', '33%', 'of threads and meetings started by her', 'Top 6%'),
            ('Decision-maker attendance', '13 of 22', 'client calls with a decision maker', 'Top 12%'),
        ],
        quote=None,   # no Q&A answers yet
        qa=[],
    ),
    dict(
        slug='richard-maisey',
        name='Richard Maisey',
        role='Chief Client Officer',
        company='PASHN',
        logo='pashn-media-agency-colour.svg',
        photo='richard-maisey.jpg',
        award='Trusted Partner',
        month='November 2026',
        citation='Clients turn to them for strategic guidance. They collaborate and consult by '
                 'leading deep, strategic conversations.',
        calls=49,
        stats=[
            ('High-sentiment moments', '52', 'positive moments across 20 calls', 'Top 10%'),
            ('Strategy and planning calls', '14', '29% of his calls', 'Top 14%'),
            ('Depth of strategy calls', '50%', 'of the conversation on strategy calls', 'Top 16%'),
        ],
        quote=None,   # no Q&A answers yet
        qa=[],
    ),
    dict(
        slug='angela-genoble',
        name='Angela Genoble',
        role='Senior Account Director',
        company='Acceleration Partners',
        logo='acceleration-partners-colour.png',
        logo_scale=1.4,
        photo='angela-genoble.jpg',
        award='Growth Leader',
        month='November 2026',
        citation='Steers calls toward new opportunities by constantly leading with expansion and '
                 'building advocacy in the relationship.',
        calls=45,
        stats=[
            ('New stakeholder contacts', '17', 'new client contacts engaged', 'Top 3%'),
            ('Expansion and growth focus', '26%', 'of call time', 'Top 3%'),
            ('Balanced conversations', '21 of 41', 'calls with an even two-way split', 'Top 3%'),
        ],
        quote="Know your client's business goals better than your own deliverables. "
              "Then bring them ideas before they ask.",
        qa=[
            ('How did you end up in client service, and what keeps you in it?',
             "I've been in the industry since college when I started as an intern. What keeps "
             "me in it is that the work is never abstract. I get to help real people hit goals "
             "they care about, and the relationships outlast any single campaign."),
            ("What's the client moment you're proudest of?",
             "Working with a client on something they're passionate about, and watching it come "
             "to fruition. The best part is when they're excited enough about the work to share "
             "it with their leadership team."),
            ('How do you bring growth into the conversation without it feeling like a sales pitch?',
             "I start from the client's goals. When I'm clear on what they're trying to hit this "
             "year, “what else could we do?” is a natural question."),
            ("What's the clearest signal that a client is ready to do more with you?",
             "I start the “what else?” conversation myself, out of genuine curiosity. I ask what "
             "goals sit beyond the current program, and the clearest signal is how they respond: "
             "they open up about bigger plans or pull more people from their team onto calls. I "
             "encourage it by getting them talking about what else they're working on, getting "
             "curious, asking questions and offering a perspective on how we can help."),
            ('How do you spot launches, markets or problems mentioned mid-delivery, and turn them into something?',
             "I listen for the offhand comment, like a new product, a new region or a pain point, "
             "and I write it down in the moment. Then I follow up after the call with a short "
             "idea tied to what they said, so it feels like attention and not a pitch."),
            ('How do you build relationships beyond your main contact, and why does it matter for growth?',
             "I ask for introductions whenever someone else's work touches the program, and I "
             "invite them to the calls where their input matters. Growth decisions rarely sit "
             "with one person, and a broader relationship protects you when your main contact "
             "changes roles."),
            ('How do you make sure clients do as much of the talking as you do?',
             "I give them space to speak. I don't come in with a scripted agenda of what I want "
             "to cover. I let the conversation flow, and the best opportunities usually come out "
             "of that."),
            ('When is pushing for growth the wrong move?',
             "When the foundation is shaky. If performance is off, trust is low or the client is "
             "in a tough stretch, fix that first. Growth asks land best after you've delivered."),
            ('How do you use Kaizan day to day, and has it helped you spot a growth opportunity?',
             "I use it to see where my time with clients goes, and to check that growth is "
             "getting airtime on calls and not only reporting. I also use it to look back at "
             "asks and deliverables, so what I'm pulling together lines up with what we talked "
             "about on calls."),
            ('Best advice for someone new to account management?',
             "Know your client's business goals better than your own deliverables. Then bring "
             "them ideas before they ask."),
        ],
    ),
]

# What each award stat measures and why it matters, shown under the stat on a
# winner's profile. Every stat label used in HALL_OF_FAME needs an entry here.
HOF_STAT_WHY = {
    'Post-call follow-up speed':
        "How long it takes to send a follow-up after a client call. A quick follow-up shows "
        "the client they were listened to and keeps the actions moving while the call is fresh.",
    'Median reply speed':
        "The typical time it takes to reply to a client email. Fast replies tell clients "
        "they're a priority and stop small questions turning into frustrations.",
    'Reply consistency':
        "How evenly reply speed holds up from one client account to the next. Every client "
        "gets the same quick service, not just the biggest or the loudest.",
    'Response consistency':
        "How evenly reply speed holds up from one client account to the next. Every client "
        "gets the same quick service, not just the biggest or the loudest.",
    'High-sentiment moments':
        "Points on calls where Kaizan picked up the client being really positive. They show "
        "a relationship that's working, from the client's side.",
    'Strategy and planning calls':
        "Calls spent on strategy and planning rather than status updates. These are the "
        "conversations where clients start to see someone as an adviser, not just a supplier.",
    'Depth of strategy calls':
        "How much of a strategy call is actually spent on strategy. A higher share means real "
        "thinking time with the client, not an update with a bit of planning at the end.",
    'Stakeholder breadth':
        "The average number of client contacts they talk to on each account. When lots of "
        "people know you, the relationship doesn't hang on one person.",
    'Stakeholder reach':
        "How many client contacts they were in touch with in total. More contacts means a "
        "wider view of what's really going on with their clients.",
    'New stakeholder contacts':
        "New people at the client they started talking to this month. Every new contact is "
        "someone else who knows the agency, which helps when it's time to grow the account.",
    'Proactivity':
        "The share of email threads and meetings they started, rather than the client. "
        "Getting in touch first means clients hear ideas and updates before they have to ask.",
    'Decision-maker attendance':
        "How often the client's decision makers join their calls. Time with the people who "
        "sign off budgets keeps the work visible where it counts.",
    'Client-facing time':
        "The share of their communication time spent with clients rather than internally. "
        "It's time put straight into the relationship.",
    'Expansion and growth focus':
        "The share of call time spent on growing the account, like new services or a bigger "
        "scope. It's where new revenue usually starts.",
    'Balanced conversations':
        "Calls where the agency side does between 40% and 60% of the talking. A two-way call "
        "means the client is being heard, not just presented to.",
    'Contribution on balanced calls':
        "On those two-way calls, how often they spoke a meaningful part. It shows they're "
        "properly involved in the conversation, not just sitting in.",
}


# Kaizan Awards categories: colour + icon per award, from the monthly winners
# email. Every winner's `award` must be one of these keys; the colour (with its
# light/dark shades) tints the badge, photo frame and stat pills, and the icon
# (assets/img/awards/<slug>.svg) sits on a yellow coin like the email's.
AWARD_CATEGORIES = {
    'Client Service Team of the Month': dict(
        slug='team-of-the-month', color='#FFB900', light='#FFD133', dark='#E6A700', team=True,
        pillar='',
        desc='Goes to the team whose client accounts were in the best shape that month. That means '
             'the highest average CARE™ score, with Kaizan on their client calls.'),
    'Client Champion': dict(
        slug='client-champion', color='#4CC9F0', light='#9FE3F8', dark='#1E7CA0',
        pillar='Client satisfaction', care_id='care-satisfaction',   # card on /product/
        desc='For the person who puts their clients first. They give clients real time and '
             'attention, and their clients notice.'),
    'Account Excellence': dict(
        slug='account-excellence', color='#FF66C4', light='#FF9ED9', dark='#C2358F',
        pillar='Activity with stakeholders', care_id='care-activity',   # card on /product/
        desc="For the person who gets in touch before they're asked to, and knows lots of people "
             "on each account rather than relying on one contact."),
    'Trusted Partner': dict(
        slug='trusted-partner', color='#B388FF', light='#D4BDFF', dark='#5A2EC4',
        pillar='Relationship strength', care_id='care-relationship',   # card on /product/
        desc='For the person clients call when they want advice. Their calls go past the weekly '
             'update and into proper strategy.'),
    'Growth Leader': dict(
        slug='growth-leader', color='#14C6B8', light='#7FDFD6', dark='#0B7F76',
        pillar='Expansion opportunities', care_id='care-expansion',   # card on /product/
        desc='For the person who keeps spotting new ways to grow an account, and whose clients are '
             'happy to recommend them.'),
}


def _hof_cat_style(w: dict) -> str:
    c = AWARD_CATEGORIES[w['award']]
    return f'--cat:{c["color"]};--cat-light:{c["light"]};--cat-dark:{c["dark"]}'


def _hof_award_html(w: dict, depth: int, big: bool = False) -> str:
    """Award badge: yellow coin with the category icon, then the award name with
    its last word in the category colour (as in the winners email), then the month."""
    c = AWARD_CATEGORIES[w['award']]
    src = f'assets/img/awards/{c["slug"]}.svg'
    coin = (f'<span class="hof-coin" aria-hidden="true"><span>'
            f'<img src="{relpath(depth)}{src}{asset_v(src)}" alt=""></span></span>')
    first, _, last = w['award'].rpartition(' ')
    name = f'{E(first)} <b>{E(last)}</b>' if first else f'<b>{E(last)}</b>'
    cls = 'hof-award hof-award--lg' if big else 'hof-award'
    return (f'<span class="{cls}">{coin}<span class="hof-award-name">{name}</span>'
            f'<span class="hof-award-month">{E(w["month"])}</span></span>')


def _hof_byline(w: dict) -> str:
    return ' · '.join(x for x in (w['role'], w['company']) if x)


def _hof_logo_img(w: dict, depth: int) -> str:
    src = f'assets/img/clients/{w["logo"]}'
    # logo_scale resizes logos (e.g. a short wordmark, or one with no padding) to match the others visually.
    k = f' style="--k:{w["logo_scale"]}"' if w.get('logo_scale') else ''
    return (f'<img class="hof-logo" src="{relpath(depth)}{src}{asset_v(src)}"{k} '
            f'alt="{E(w["company"])}" decoding="async">')


def _hof_byline_html(w: dict, depth: int, cls: str) -> str:
    """Role, then the company logo below it (or the company name when there's no logo)."""
    if not w.get('logo'):
        by = _hof_byline(w)
        return f'<p class="{cls}">{E(by)}</p>' if by else ''
    # Role on its own line, logo underneath, so a long title doesn't crowd the logo.
    role = f'<span class="role">{E(w["role"])}</span>' if w['role'] else ''
    return f'<p class="{cls} hof-by-logo">{role}{_hof_logo_img(w, depth)}</p>'


def _hof_photo(w: dict, depth: int, cls: str) -> str:
    if w['photo']:
        src = f'assets/img/people/{w["photo"]}'
        return (f'<div class="{cls}"><img src="{relpath(depth)}{src}{asset_v(src)}" '
                f'alt="{E(w["name"])}" loading="lazy" decoding="async"></div>')
    initials = ''.join(part[0] for part in w['name'].split()[:2]).upper()
    return f'<div class="{cls} is-initials" aria-hidden="true"><span>{E(initials)}</span></div>'


def _hof_head(title: str, depth: int, desc: str) -> str:
    css, js = 'assets/css/hall-of-fame.css', 'assets/js/hall-of-fame.js'
    return page_head(title, depth, desc,
                     extra_head=f'<link rel="stylesheet" href="{relpath(depth)}{css}{asset_v(css)}">'
                                f'<script defer src="{relpath(depth)}{js}{asset_v(js)}"></script>')


def _hof_about_html() -> str:
    """About the Kaizan Awards: why we run them, how winners are chosen, and a
    card per category (its colour, coin icon, CARE pillar and description)."""
    def coin(c):
        src = f'assets/img/awards/{c["slug"]}.svg'
        return (f'<span class="hof-coin hof-coin--xl" aria-hidden="true"><span>'
                f'<img src="{relpath(1)}{src}{asset_v(src)}" alt=""></span></span>')

    cards = []
    for name, c in AWARD_CATEGORIES.items():
        first, _, last = name.rpartition(' ')
        tag = (f'<span class="hof-cat-tag">Team award</span>' if c.get('team')
               else f'<a class="hof-cat-tag hof-cat-tag--link" href="{relpath(1)}product/#{c["care_id"]}">'
                    f'CARE™ · {E(c["pillar"])} <span aria-hidden="true">&rarr;</span></a>')
        cards.append(f'''
          <div class="hof-cat{" hof-cat--team" if c.get("team") else ""}" style="--cat:{c["color"]}">
            <div class="hof-cat-head">{coin(c)}<h3>{E(first)} <b>{E(last)}</b></h3></div>
            {tag}
            <p>{E(c["desc"])}</p>
          </div>''')
    how = [
        ('Based on real data', 'We look at what actually happened on their client calls and emails, '
                               'scored against the CARE™ Client Health Model. Nobody votes and nobody '
                               'gets nominated.'),
        ('Open to everyone on Kaizan', "If you use Kaizan, wherever you are, you're in the running "
                                       "every month."),
        ('No need to enter', 'Just keep doing good work for your clients. We announce the winners at '
                             'the start of each month.'),
    ]
    how_html = ''.join(f'<li><span class="n">{i}</span><div><h4>{E(t)}</h4><p>{E(d)}</p></div></li>'
                       for i, (t, d) in enumerate(how, 1))
    return f'''<section class="hof-about">
        <div class="hof-about-inner">
          <div class="hof-about-why">
            <span class="hof-bubble">About the Kaizan Awards</span>
            <h2 class="hof-about-title">Why we run the Kaizan Awards</h2>
            <p>A lot of the best client service never gets noticed. Clients feel it, but it rarely
              shows up anywhere the rest of the business can see.</p>
            <p>We started the Kaizan Awards to change that. Each month we pick out the people and teams
              who did the best work for their clients, then ask them how they do it, so everyone else can
              pick up a few ideas.</p>
          </div>
          <ol class="hof-how">{how_html}</ol>
        </div>
        <div class="hof-cats-wrap">
          <h2 class="hof-about-title">The award categories</h2>
          <p class="hof-cats-sub">There are four individual awards, one for each part of the CARE™ Client Health Model, and one for a whole team.</p>
          <div class="hof-cats">{"".join(cards)}
          </div>
        </div>
      </section>'''


def render_hall_of_fame() -> str:
    wm = 'assets/img/awards/kaizan-awards-wordmark-white.png'   # white: needs the black hero band
    trophy = 'assets/img/awards/kaizan-trophy.png'
    def card(w):
        return f'''
        <a class="hof-card" href="{w["slug"]}/" style="{_hof_cat_style(w)}">
          <div class="hof-card-top">{_hof_award_html(w, 1)}</div>
          <div class="hof-card-body">
            <div class="hof-card-head">
              {_hof_photo(w, 1, "hof-card-photo")}
              <div>
                <h2 class="hof-card-name">{E(w["name"])}</h2>
                <p class="hof-card-by">{E(w["role"])}</p>
              </div>
            </div>
            {f'<div class="hof-card-logo">{_hof_logo_img(w, 1)}</div>' if w.get('logo') else ''}
            {f'<blockquote class="hof-card-quote">&ldquo;{E(w["quote"])}&rdquo;</blockquote>' if w['quote'] else ''}
            <span class="hof-card-more">{"Read" if w["qa"] else "See"} {E(w["name"].split()[0])}&rsquo;s {"story" if w["qa"] else "numbers"} &rarr;</span>
          </div>
        </a>'''
    from datetime import datetime
    # One section per month, newest first; within a month, awards in AWARD_CATEGORIES order.
    months = []
    for w in HALL_OF_FAME:
        if w['month'] not in months:
            months.append(w['month'])
    months.sort(key=lambda m: datetime.strptime(m, '%B %Y'), reverse=True)
    order = list(AWARD_CATEGORIES)
    sections = ''.join(f'''
        <div class="hof-month">
          <h2 class="hof-month-title">{E(m)} <span>winners</span></h2>
          <div class="hof-grid">{''.join(card(w) for w in sorted(
              (w for w in HALL_OF_FAME if w['month'] == m), key=lambda w: order.index(w['award'])))}
          </div>
        </div>''' for m in months)
    body = f'''
    {nav_html(1)}
    <main class="hof">
      <section class="hof-hero">
        <div class="hof-hero-inner">
          <div class="hof-hero-copy">
            <h1 class="hof-h1">The Client Service Hall of Fame</h1>
            <p class="hof-lede">The people behind the best client relationships, and how they do it.
              Each Kaizan Monthly Award winner shares the habits, rules and lessons that keep their clients coming back.</p>
          </div>
          <div class="hof-hero-trophy">
            <img src="{relpath(1)}{trophy}{asset_v(trophy)}" alt="" width="671" height="752">
            <div class="hof-plinth" aria-hidden="true"><span class="hof-plinth-top"></span><span class="hof-plinth-front"></span></div>
          </div>
        </div>
        <img class="hof-hero-wordmark" src="{relpath(1)}{wm}{asset_v(wm)}" alt="The Kaizan Awards" width="500" height="235">
      </section>
      <section class="hof-band">{sections}
      </section>
      {_hof_about_html()}
    </main>
    {footer_html(1)}
    '''
    return _hof_head('Client Service Hall of Fame', 1,
                     'Kaizan Award winners share the habits, rules and lessons behind great client '
                     'relationships.') + body + page_foot()


def _hof_unit(unit: str) -> str:
    """Stat unit after the number; long ones ("client contacts") drop to their own line on phones."""
    if not unit:
        return ''
    cls = ' class="is-long"' if len(unit) > 4 else ''
    return f'<small{cls}>{E(unit)}</small>'


def render_hall_of_fame_winner(w: dict) -> str:
    first = w['name'].split()[0]
    # Interview as a chat: Kaizan's questions (yellow bubbles, Kaizan icon) and
    # the winner's answers (white bubbles, their photo). hall-of-fame.js pops
    # each bubble in as it scrolls into view.
    k_src = 'assets/img/kaizan-icon.png'
    k_av = f'<img src="{relpath(2)}{k_src}{asset_v(k_src)}" alt="">'
    if w['photo']:
        w_src = f'assets/img/people/{w["photo"]}'
        w_av = f'<img src="{relpath(2)}{w_src}{asset_v(w_src)}" alt="">'
    else:
        w_av = f'<span>{E(first[0])}</span>'
    qa_html = []
    for i, (q, a) in enumerate(w['qa']):
        if isinstance(a, list):
            ans = '<ol class="hof-tips">' + ''.join(
                f'<li><span class="n">{n}</span><p>{E(t)}</p></li>' for n, t in enumerate(a, 1)) + '</ol>'
        else:
            ans = ''.join(f'<p>{E(para)}</p>' for para in a.split('\n\n'))
        qa_html.append(f'''
        <div class="hof-qa">
          <div class="hof-q-row" data-hof-reveal>
            <span class="hof-av hof-av--k" aria-hidden="true">{k_av}</span>
            <h2 class="hof-q"><span class="hof-q-n">{i + 1:02d}</span>{E(q)}</h2>
          </div>
          <div class="hof-a-row" data-hof-reveal>
            <div class="hof-a">{ans}</div>
            <span class="hof-av" aria-hidden="true">{w_av}</span>
          </div>
        </div>''')
    stats_html = ''.join(
        f'<div class="hof-stat{" is-wide" if len(val) > 6 else ""}"><div class="lbl">{E(lbl)}</div>'
        f'<div class="val">{E(val)}{_hof_unit(unit)}</div>'
        f'<div class="rank">{E(rank)} of the market</div>'
        f'<p class="why">{E(HOF_STAT_WHY[lbl])}</p></div>'
        for lbl, val, unit, rank in w['stats'])
    pull_html = f'''<section class="hof-pull">
        <blockquote>&ldquo;{E(w["quote"])}&rdquo;</blockquote>
        <cite>{E(first)}</cite>
      </section>''' if w['quote'] else ''
    if qa_html:
        interview_html = f'''<section class="hof-interview">
        <h2 class="hof-interview-title">In {E(first)}&rsquo;s words</h2>
        <p class="hof-interview-sub">We asked {E(first)} how they look after their clients.</p>
        {''.join(qa_html)}
      </section>'''
    else:
        # Not answered yet: one Kaizan bubble asking, and a "Coming soon…" typing reply.
        interview_html = f'''<section class="hof-interview">
        <h2 class="hof-interview-title">In {E(first)}&rsquo;s words</h2>
        <div class="hof-qa">
          <div class="hof-q-row" data-hof-reveal>
            <span class="hof-av hof-av--k" aria-hidden="true">{k_av}</span>
            <h2 class="hof-q">How did you end up in client service, and what keeps you in it?</h2>
          </div>
          <div class="hof-a-row" data-hof-reveal>
            <div class="hof-a hof-a--typing">Coming soon<span class="dots" aria-hidden="true"><span></span><span></span><span></span></span></div>
            <span class="hof-av" aria-hidden="true">{w_av}</span>
          </div>
        </div>
      </section>'''
    body = f'''
    {nav_html(2)}
    <main class="hof" style="{_hof_cat_style(w)}">
      <section class="hof-profile">
        <div class="hof-profile-copy">
          <a class="hof-back" href="../">&larr; Client Service Hall of Fame</a>
          <span class="hof-bubble">Kaizan Award winner</span>
          <h1 class="hof-h1">{E(w["name"])}</h1>
          {_hof_byline_html(w, 2, "hof-by")}
          {_hof_award_html(w, 2, big=True)}
          <p class="hof-citation">{E(w["citation"])}</p>
        </div>
        {_hof_photo(w, 2, "hof-profile-photo")}
      </section>
      {pull_html}
      <section class="hof-stats">
        <h2 class="hof-stats-title">The numbers behind the award</h2>
        <p class="hof-stats-sub">{E(w["month"])}, across {w["calls"]} client calls, measured by Kaizan.</p>
        <div class="hof-stats-grid">{stats_html}</div>
      </section>
      {interview_html}
      <section class="hof-more">
        <a class="kz-btn kz-btn-black" href="../">Meet the Hall of Fame</a>
      </section>
    </main>
    {footer_html(2)}
    '''
    desc = (f'{w["name"]}, {w["role"]} at {w["company"]} and Kaizan {w["award"]} for {w["month"]}, '
            f'on the habits behind great client service.')
    return _hof_head(f'{w["name"]} · Client Service Hall of Fame', 2, desc) + body + page_foot()




# ─────────────────────────────────────────────────────────────────────
# KNOWLEDGE HUB  ("Straight answers on client success and AI" - Q&A base)
# ─────────────────────────────────────────────────────────────────────

# Plain-language glossary / Q&A, grouped into topics. Each answer is written
# to stand alone (readable by a person or a language model).
KNOWLEDGE_HUB_DATA = [
    ('Client intelligence', [
        ('What is client intelligence?',
         "Client intelligence is the practice of turning every interaction across a client "
         "relationship into a structured, real-time view of account health, risk, and opportunity. It "
         "reads the calls, emails, and meetings that fill a relationship, not just the activity logged "
         "in a CRM. The point isn't to record what happened. It's to know what to do next, before a "
         "renewal forces the question."),
        ('How does client intelligence help an agency managing multiple clients?',
         "Client intelligence gives an agency one current view of every client at once, so nothing "
         "slips while attention is on the loudest account. It surfaces which relationships need "
         "attention now, which are quietly slipping, and which are ready to grow, the way a great "
         "account director would if they could sit in on every call."),
        ('How is client intelligence different from a CRM?',
         "Client intelligence reads the relationship, while a CRM stores what you log about it. A CRM "
         "tells you what someone remembered to type in. Client intelligence works from the actual "
         "conversations across calls, emails, and meetings, where intent and risk show up long before "
         "anyone updates a record."),
        ('What data sources feed client intelligence?',
         "Client intelligence draws on communication data (calls, emails, meeting transcripts), "
         "engagement activity, support history, and CRM records. The sharpest signals usually sit in "
         "conversation data, because that's where a client reveals intent and frustration first."),
    ]),
    ('Client success fundamentals', [
        ('What is client success?',
         "Client success, often called customer success in SaaS, is the practice of proactively "
         "helping clients reach their goals so they stay, grow, and refer you. It's a revenue "
         "function, not a support desk, and in agencies it lives inside account management."),
        ('What does an account manager do?',
         "An account manager owns the client relationship and works to keep clients happy, retained, "
         "and growing. Day to day that means running the relationship, leading reviews, catching risks "
         "early, proving the value of the work, and finding room to grow the account."),
        ('What is the difference between account management and client success?',
         "Account management owns the commercial relationship (renewals, growth, the day-to-day), "
         "while client success is the proactive discipline of making sure clients reach their goals. "
         "In agencies the two usually sit in the same role. The cleanest split: client success is "
         "whether the client wins, account management is whether the account grows."),
        ('What is the difference between client success and client support?',
         "Client success is proactive and long-term, while client support is reactive and "
         "issue-by-issue. Support answers the question a client asks today. Success makes sure the "
         "client reaches their goals across the whole relationship."),
        ('What is a client success plan?',
         "A client success plan is a documented strategy that ties a client's goals to the milestones, "
         "owners, and metrics needed to reach them. A good one defines success in the client's terms, "
         "not yours, and makes progress measurable."),
        ('How do you become a trusted advisor to a client?',
         "You become a trusted advisor by moving from order-taker to someone who shapes the client's "
         "decisions, which means understanding their business goals and tying your work to them. It "
         "comes from proactive insight, honest pushback, and showing up with the next idea before the "
         "client asks."),
    ]),
    ('Client onboarding', [
        ('What is client onboarding?',
         "Client onboarding is the process of bringing a new client into your agency and setting the "
         "relationship up to deliver, from kickoff and goal-setting through to access, expectations, "
         "and the first results. It's the highest-leverage moment for retention, because most churn is "
         "won or lost in the first few weeks."),
        ('What should a client onboarding process include?',
         "A strong onboarding process includes a clean handoff from sales to delivery, a kickoff "
         "meeting, a questionnaire to capture goals and access, a clear scope and stakeholder map, and "
         "a plan for the first 30 days. The aim is a fast first win and a client who leaves kickoff "
         "thinking this feels organised."),
        ('What questions should you ask a new client during onboarding?',
         "The most useful onboarding questions cover the client's goals, how they define success, who "
         "the decision-makers are, what their last agency got wrong, and how they prefer to "
         "communicate. Keep the list tight, under fifteen questions, and only ask what the sales "
         "process didn't already answer."),
        ('How do you onboard a client without losing them early?',
         "You hold onto new clients by delivering a quick early win, setting expectations clearly, and "
         "showing you understand their business from day one. A smooth, organised start builds the "
         "trust that carries the relationship through the first rough patch, which is usually when "
         "early churn happens."),
    ]),
    ('Retention and revenue', [
        ('What is client retention?',
         "Client retention is the rate at which a business keeps its clients over a set period, and "
         "the work that goes into keeping them. It's the foundation of stable revenue, because keeping "
         "a client costs far less than winning a new one."),
        ('How do you calculate client retention rate?',
         "Client retention rate is the percentage of clients you keep over a period, not counting new "
         "wins. Calculate it as: (clients at the end of the period - new clients gained) / clients at "
         "the start, times 100. Track it alongside revenue retention, since losing one large client "
         "hurts more than losing several small ones."),
        ('What is a good client retention rate?',
         "A healthy agency client retention rate is usually cited around 80 to 90% a year, though it "
         "varies by sector and service model. What matters more than the benchmark is the trend in "
         "your own numbers and the revenue behind each client, because one large account leaving "
         "outweighs several small ones."),
        ('What is net revenue retention (NRR) and how is it calculated?',
         "Net revenue retention (NRR) is the percentage of recurring revenue you keep from existing "
         "clients over a period, including growth and after losses. Calculate it as: (starting revenue "
         "+ expansion - contraction - churn) / starting revenue. Above 100% means you can grow from "
         "your existing clients alone."),
        ('What is time-to-value and why does it matter?',
         "Time-to-value is how long it takes a new client to see a first meaningful result from "
         "working with you. Shortening it is one of the most reliable ways to reduce early churn, "
         "because a client who sees value quickly is far more likely to stay."),
        ('How do you reduce client churn?',
         "You reduce client churn by catching at-risk clients early, fixing the root cause, and "
         "proving value before the renewal conversation starts. The biggest lever is timing: act on "
         "the warning signals while there's still room to change the outcome, not after the client has "
         "decided to leave."),
    ]),
    ('Client health and risk', [
        ('What is a client health score?',
         "A client health score is a single metric that estimates how likely a client is to renew, "
         "leave, or grow. It blends signals like engagement, sentiment, delivery, and communication "
         "frequency so a team knows which relationships need attention first."),
        ('How do you calculate a client health score?',
         "You calculate a client health score by picking the signals that predict retention, weighting "
         "them by importance, and combining them into one score. Common inputs are engagement, "
         "response times, sentiment, delivery against expectations, and payment behaviour. The right "
         "weighting comes from what actually predicts churn in your own client base."),
        ('What are the warning signs a client is about to leave?',
         "The earliest warning signs are behavioural: replies slow down, meetings get missed or "
         "shortened, scope shrinks, and new stakeholders start appearing on calls. These show up well "
         "before a client gives notice, which is exactly why they're worth tracking."),
        ('What is an at-risk client?',
         "An at-risk client is one showing signals of an elevated chance of leaving or cutting back at "
         "renewal. Typical triggers are falling engagement, an unresolved complaint, a lost champion, "
         "or a gap between the value promised and the value the client feels."),
    ]),
    ('Scope, expectations, and communication', [
        ('What is scope creep?',
         "Scope creep is the gradual expansion of a project beyond its agreed boundaries, usually "
         "through small, undocumented additions that pile up over time. Left unmanaged it erodes "
         "margin and breeds resentment on both sides."),
        ('How do you prevent scope creep?',
         "You prevent scope creep with a specific scope of work, a clear definition of what counts as a "
         "change request, and documentation of every request as it lands. Catching the small asks "
         "early, and naming them as out of scope politely, is what keeps a project profitable."),
        ('How do you manage client expectations?',
         "You manage client expectations by agreeing what success looks like up front, being honest "
         "about timelines and trade-offs, and communicating before problems land rather than after. "
         "Clear, proactive communication is the single biggest driver of whether a client feels well "
         "served."),
        ('How do you keep clients happy?',
         "You keep clients happy by delivering results, communicating proactively, and consistently "
         "connecting your work to their business goals. It comes from a client feeling understood and "
         "seeing value, not from speed alone, and the agencies that retain best treat communication as "
         "part of the deliverable."),
        ('How do you handle an unhappy client?',
         "You handle an unhappy client by responding quickly, listening before defending, owning what "
         "went wrong, and coming back with a concrete plan. Most relationships are recoverable if the "
         "client feels heard and sees you act, and catching the dissatisfaction early is what makes "
         "recovery possible."),
    ]),
    ('Business reviews (QBRs)', [
        ('What is a quarterly business review (QBR)?',
         "A quarterly business review (QBR) is a recurring strategic meeting where you and a client "
         "review progress, show the value delivered, and align on the next quarter. It's a "
         "relationship checkpoint, not a status update, and in agencies it's often run monthly."),
        ('What should a client business review include?',
         "A strong review covers goals and progress, the value and outcomes delivered, current "
         "challenges, and a plan for the next period. The best ones surface growth opportunities and "
         "renewal context, and they stay anchored to the client's business objectives, not your "
         "activity log."),
        ('How do you run an effective client review?',
         "You run an effective review by preparing around the client's goals, leading with outcomes "
         "instead of activity, and using the time to set direction. Bring the numbers on value "
         "delivered, get the right people in the room, and leave with owned next steps."),
        ('How often should you review clients?',
         "Most teams run a formal client review quarterly, with lighter monthly check-ins, though the "
         "right cadence depends on account size and complexity. Larger or strategic clients usually "
         "warrant more frequent reviews, and smaller ones often do fine with a lighter touch."),
    ]),
    ('Client reporting', [
        ('What should a client report include?',
         "A strong client report leads with progress against the client's goals, shows the outcomes "
         "and value delivered, explains what the numbers mean, and sets out what's next. The best "
         "reports translate activity into business impact, rather than handing the client a pile of "
         "metrics to interpret."),
        ('How often should you report to clients?',
         "Most agencies report monthly, with a deeper review quarterly, though the right rhythm depends "
         "on the client and the pace of the work. Consistency matters more than frequency, because a "
         "predictable report a client can rely on builds more trust than sporadic detail."),
    ]),
    ('Expansion and growth', [
        ('What is account expansion?',
         "Account expansion is revenue growth from existing clients through additional services, wider "
         "scope, and larger retainers. It's one of the most efficient ways to grow, because expanding "
         "a happy client costs far less than winning a new one."),
        ('What is the difference between upsell and cross-sell?',
         "An upsell grows what a client already buys (a bigger retainer, more scope), while a "
         "cross-sell adds a different service alongside it. An upsell deepens the commitment, and a "
         "cross-sell broadens it."),
        ('How do you identify expansion opportunities with a client?',
         "You spot expansion by reading the signals that a client is ready for more: strong results, "
         "new goals, growing teams, or needs raised in conversation. The clearest of these usually "
         "surface in what clients say on calls, where they describe problems your current scope "
         "doesn't cover yet."),
    ]),
    ('Metrics and benchmarks', [
        ('What is churn rate and how is it calculated?',
         "Churn rate is the percentage of clients or revenue lost over a period. Client churn is "
         "clients lost divided by clients at the start of the period; revenue churn swaps client "
         "counts for recurring revenue. Revenue churn is often the more useful number, because not "
         "every client is worth the same."),
        ('What is client lifetime value (LTV)?',
         "Client lifetime value (LTV) is the total revenue you can expect from one client across the "
         "whole relationship. Paired with the cost to acquire them, it shows whether the economics "
         "hold up, with a healthy LTV to acquisition-cost ratio often cited near 3 to 1."),
        ('What is the difference between NPS, CSAT, and CES?',
         "NPS, CSAT, and CES each measure something different. NPS (net promoter score) gauges "
         "long-term loyalty and likelihood to recommend, CSAT (customer satisfaction) measures how "
         "happy a client was with a specific interaction, and CES (customer effort score) measures how "
         "easy that interaction was. Used together they give a fuller picture than any one alone."),
    ]),
    ('AI for client management and account managers', [
        ('How is AI used in account management?',
         "AI is used in account management to read client conversations at scale, flag risk and "
         "opportunity early, and prepare the account manager for reviews and renewals. Its real edge "
         "is coverage: AI can read every call, email, and meeting across a whole book of clients, "
         "which no team can do by hand."),
        ('How can AI help account managers manage multiple clients?',
         "AI helps account managers cover a full book of clients by keeping a current view of every "
         "relationship, not just the ones touched this week. It reads the calls, emails, and meetings "
         "across every account, flags who needs attention, and takes the manual tracking off the "
         "manager's plate, so a lean team can give each client the attention once reserved for the top "
         "few."),
        ('Can AI predict client churn?',
         "Yes. AI predicts churn by spotting patterns across engagement, sentiment, and conversation "
         "data that tend to come before a client leaves. The value is timing: it flags risk early "
         "enough to act, not after the decision is made."),
        ('What is conversation intelligence?',
         "Conversation intelligence is the use of AI to analyse calls, emails, and meetings for "
         "sentiment, risk, intent, and opportunity. For client teams it turns thousands of scattered "
         "interactions into signals you can act on, instead of insight that stays buried in "
         "transcripts and inboxes."),
        ('How does AI help agencies prove value to clients?',
         "AI helps agencies prove value by pulling the evidence of work and outcomes together for "
         "reviews and renewals, so an account manager walks in prepared rather than scrambling. It "
         "surfaces what was delivered, where results landed, and what's next, which is the case that "
         "keeps a client renewing."),
    ]),
    ('Voice of client', [
        ('What is voice of client (voice of customer)?',
         "Voice of client, also known as voice of customer (VoC), is the structured capture and "
         "analysis of what clients say about their needs, expectations, and experience. It puts the "
         "client's actual words into your decisions, so teams act on evidence instead of assumption."),
        ('How do you collect voice of client data?',
         "You collect it from surveys, interviews, reviews, and increasingly from the conversations "
         "that already happen on calls, emails, and meetings. Analysing existing conversations scales "
         "best, because it captures honest, in-context feedback without asking clients to do more "
         "work."),
        ('How do you turn client feedback into action?',
         "You turn feedback into action by grouping what clients say into themes, ranking them by "
         "impact and frequency, routing each to the team that owns it, and closing the loop with the "
         "client. Insight only pays off when it changes a decision."),
    ]),
]


def render_knowledge_hub() -> str:
    toc_html = '\n'.join(
        f'<li><span class="num">{i+1:02d}</span>'
        f'<a href="#{faq_anchor(name)}">{E(name)}</a></li>'
        for i, (name, _qs) in enumerate(KNOWLEDGE_HUB_DATA)
    )
    sections_html = []
    for i, (name, qs) in enumerate(KNOWLEDGE_HUB_DATA):
        items_html = '\n'.join(
            f'''<details class="kz-faq-item">
              <summary>
                <h3>{E(q)}</h3>
                <span class="ic" aria-hidden="true">+</span>
              </summary>
              <p>{E(a)}</p>
            </details>''' for q, a in qs
        )
        sections_html.append(f'''
        <section id="{faq_anchor(name)}" class="kz-faq-section">
          <div class="head">
            <span class="num">{i+1:02d}</span>
            <h2 class="kz-h2" style="font-size:22px;font-weight:600;letter-spacing:-0.01em;">{E(name)}</h2>
          </div>
          {items_html}
        </section>''')

    body = f'''
    {nav_html(1, active='Resources')}

    <section class="kz-section-tight" style="padding-top:60px;border-bottom:1px solid var(--kz-line);">
      <div class="kz-eyebrow">Knowledge Hub · Client success &amp; account management</div>
      <h1 class="kz-h1" style="margin-top:18px;max-width:1100px;">
        <span class="kz-mark kz-mark-tight">Client success</span> and account management: FAQs
      </h1>
      <p class="kz-lede" style="margin-top:18px;max-width:820px;">
        A resource hub of the questions agency account managers and client teams actually search for,
        from onboarding and retention to client health, reporting, and using AI across a full book of
        clients.
      </p>
    </section>

    <section class="kz-faq-toc">
      <div class="kz-eyebrow" style="margin-bottom:14px;">On this page</div>
      <ol>{toc_html}</ol>
    </section>

    <section class="kz-faq-body kz-kh-body">
      <div class="kz-faq-content kz-kh-content">
        {''.join(sections_html)}
      </div>
    </section>

    {footer_html(1)}
    '''
    return page_head('Knowledge Hub', 1,
                     'FAQs on client success and account management: client intelligence, onboarding, '
                     'retention, client health, reporting, expansion, metrics and AI.',
                     extra_head=resources_head(1)) + body + page_foot()


# ─────────────────────────────────────────────────────────────────────
# WRITE
# ─────────────────────────────────────────────────────────────────────

def render_client_health_playbook_confirmation() -> str:
    """/client-health-playbook-confirmation/ (UK; /us/ is mirrored) - where the Client Health Playbook
    form (assets/js/playbook.js) sends the visitor after a successful signup, like the white paper's
    /white-paper-confirmation/. The PDF opens in a new tab from the form; the link here is the fallback
    if the tab was blocked (the /us/ build swaps in the US PDF)."""
    body = f'''
    {nav_html(1)}

    <section class="kz-section-tight" style="min-height:60vh;display:flex;align-items:center;justify-content:center;padding:80px 0;">
      <div style="max-width:520px;width:100%;text-align:center;">
        <div class="kz-trial-badge" style="justify-content:center;"><span class="dot"></span>On its way</div>
        <h1 class="kz-h1" style="margin-top:18px;font-size:34px;">Thanks, check your inbox.</h1>
        <p class="kz-lede" style="margin-top:16px;">
          We&rsquo;ve sent the Client Health Playbook to your email address, it should land in
          the next few minutes. If it didn&rsquo;t open in a new tab, you can download it below.
        </p>
        <div style="margin-top:28px;display:flex;gap:12px;justify-content:center;flex-wrap:wrap;">
          <a class="kz-btn kz-btn-yellow" href="/assets/playbook/client-health-playbook-uk.pdf" target="_blank" rel="noopener">Download the playbook</a>
          <a class="kz-btn kz-btn-ghost" href="/">Back to homepage</a>
        </div>
      </div>
    </section>

    {footer_html(1)}
    '''
    return page_head('Thanks for downloading the playbook', 1,
                     "The Client Health Playbook is ready to download.",
                     extra_head='<meta name="robots" content="noindex">') + body + page_foot()


# ---------------------------------------------------------------------------
# Kaizan research: "The accounts that cut weren't single-threaded" (Project Proof run 1, Dec 2026).
# Gated data paper (/resources/contact-spread-before-cuts/), its thank-you page and the free
# self-assessment (/resources/contact-benchmark/). The form reuses the playbook's Mailchimp list
# and assets/js/playbook.js (data-pdf / data-confirm); build_us_locale() swaps in the US form id.
CS_PDF = '/assets/research/kaizan-data-paper-contact-spread.pdf'
CS_SOURCE = 'Kaizan analysis of 302 client accounts across 22 organisations, February to November 2026.'


def render_contact_spread() -> str:
    """/resources/contact-spread-before-cuts/ (depth 2): gated data paper landing page."""
    roles = ['Head of Client Services / CS', 'Account Director / Manager', 'Agency Leader',
             'Founder / CEO', 'C-level (COO, CFO, CRO)', 'Head of AI / CTO', 'Other']
    options = '\n'.join(f'<option>{E(r)}</option>' for r in roles)
    css = f'<link rel="stylesheet" href="{relpath(2)}assets/css/playbook.css{asset_v("assets/css/playbook.css")}">'
    js = f'<script defer src="{relpath(2)}assets/js/playbook.js{asset_v("assets/js/playbook.js")}"></script>'
    mc_q = f"?u={PB_MC['u']}&id={PB_MC['id']}&f_id={PB_MC['f_id']}"
    mc_post = 'https://kaizan.us6.list-manage.com/subscribe/post' + mc_q.replace('&', '&amp;')
    mc_json = 'https://kaizan.us6.list-manage.com/subscribe/post-json' + mc_q.replace('&', '&amp;')
    utm_inputs = ''.join(f'<input type="hidden" name="{n}" data-utm="{k}" value="">' for n, k in PB_UTM)

    def point(colour, text):
        return f'<li><i style="background:{colour}"></i><span>{text}</span></li>'

    def number(colour, big, text, note):
        return (f'<div class="pb-num" style="background:{colour}"><b>{big}</b>'
                f'<div><strong>{text}</strong><span>{note}</span></div></div>')

    findings = [
        ('#FFB900', 'Before a cut, contact was spread wider, not narrower', 'The busiest agency person carried 48% of contact before a cut and 59% before growth. Cut accounts were larger, multi-service accounts.'),
        ('#06D6A0', 'The warning was in what clients said', '42% of what clients said was risk before a cut, against 29% before growth.'),
        ('#4CC9F0', 'Delivery complaints built up weeks ahead', 'Rising 3 or more weeks before the cut in 93% of cut accounts, compared with accounts heading for growth.'),
        ('#FF6B6B', 'Growing accounts were busy, not steady', 'Fuller diaries, new client people and bursts of contact in the month before a renewal or upsell.'),
        ('#B388FF', 'What we didn&rsquo;t find evidence for', 'Single-threaded stakeholders, slower client replies, decision-makers going quiet and fading rapport.'),
    ]
    findings_html = '\n'.join(
        f'<div class="pb-habit"><b style="background:{c}">{i}</b><div><strong>{t}</strong><span>{d}</span></div></div>'
        for i, (c, t, d) in enumerate(findings, 1))
    stats = [('302', 'client accounts analysed'), ('22', 'agencies and firms'), ('9', 'findings, with caveats'),
             ('8', 'weeks before each outcome')]
    stats_html = '\n'.join(f'<div><b>{n}</b><span>{l}</span></div>' for n, l in stats)
    chart = '''<svg viewBox="0 0 720 340" role="img" aria-label="Bar chart: share of client contact carried by the busiest agency person. 48% before a cut, 59% before growth.">
            <line x1="0" y1="290" x2="720" y2="290" stroke="#6E665A"/>
            <rect x="110" y="130" width="200" height="160" fill="#FF6B6B" stroke="#000" stroke-width="3"/>
            <rect x="410" y="94" width="200" height="196" fill="#FFB900" stroke="#000" stroke-width="3"/>
            <text x="210" y="116" text-anchor="middle" font-size="40" font-weight="800" fill="#FFFBF0">48%</text>
            <text x="510" y="80" text-anchor="middle" font-size="40" font-weight="800" fill="#FFFBF0">59%</text>
            <text x="210" y="320" text-anchor="middle" font-size="15" font-weight="600" fill="#FFFBF0">Before a cut (22 accounts)</text>
            <text x="510" y="320" text-anchor="middle" font-size="15" font-weight="600" fill="#FFFBF0">Before growth (48 accounts)</text>
          </svg>'''

    body = f'''
    {nav_html(2, active='Resources')}
    <div class="pb">
    <section class="pb-hero">
      <div class="pb-in">
        <div class="pb-hero__copy">
          <div class="pb-eyebrow">Kaizan research &middot; December 2026</div>
          <h1>The accounts that cut weren&rsquo;t <span>single-threaded.</span></h1>
          <div class="pb-rule"></div>
          <p class="pb-hero__sub">What 302 agency client accounts did in the eight weeks before they cut back or grew, and what it means for how you staff, watch and report on your book.</p>
          <ul class="pb-points">
            {point('#FFB900', 'How much client contact the busiest agency person carried before a cut (48%) and before growth (59%)')}
            {point('#06D6A0', 'What clients said before a cut: 42% risk, against 29% before growth')}
            {point('#4CC9F0', 'What growing accounts looked like, and which warning signs did not hold')}
            {point('#FF6B6B', 'A 30-day plan for your largest accounts')}
          </ul>
        </div>

        <div class="pb-form" id="form">
          <form id="pb-form-el" novalidate method="post" target="_blank" action="{mc_post}" data-mc-json="{mc_json}"
                data-confirm="/resources/contact-spread-before-cuts/thank-you/" data-pdf="{CS_PDF}">
            <div class="pb-eyebrow">The data paper</div>
            <h2>Get the full paper</h2>
            <p class="pb-form__sub">Enter your details and the PDF opens in a new tab.</p>
            <div class="pb-field"><label for="pb-email">Work email <span aria-hidden="true">*</span></label>
              <input id="pb-email" type="email" name="EMAIL" autocomplete="email" placeholder="you@company.com" required>
              <div class="pb-err" role="alert"></div></div>
            <div class="pb-field"><label for="pb-role">Job title <span aria-hidden="true">*</span></label>
              <select id="pb-role" name="JOBT" required>
                <option value="" disabled selected>Select your role</option>
                {options}
              </select>
              <div class="pb-err" role="alert"></div></div>
            {utm_inputs}
            <div aria-hidden="true" style="position:absolute;left:-5000px"><input type="text" name="b_{PB_MC['u']}_{PB_MC['id']}" tabindex="-1" value=""></div>
            <button type="submit" class="pb-btn">Get the paper</button>
            <div class="pb-fail" role="alert">Something went wrong. Please try again.</div>
            <p class="pb-consent">By submitting your details to Kaizan you are showing interest in our product and so we may contact you from time to time about our product and services. You may unsubscribe from these communications at any time. Please review our <a href="https://kaizan.ai/privacy-policy/">Privacy Policy</a> for information on how to unsubscribe and our privacy practices.</p>
          </form>
        </div>
      </div>
    </section>

    <section class="pb-stats"><div class="pb-in">
      {stats_html}
    </div></section>

    <section class="pb-sec"><div class="pb-in">
      <div class="pb-eyebrow">01 &middot; The headline numbers</div>
      <h2>Count voices less. <span class="pb-hl">Hear them more.</span></h2>
      <p class="pb-lede">A big team on an account is not a safe account. When contact is spread across five people, each one hears a smaller slice of what the client is saying.</p>
      <div class="pb-nums">
        {number('#FFB900', '48%', 'of client contact carried by the busiest agency person before a cut, against 59% before growth.', '22 cut and 48 growth accounts. Partly an account-size effect.')}
        {number('#06D6A0', '42%', 'of what clients said was risk in the 8 weeks before a cut, against 29% before growth.', '28 cut and 81 growth accounts')}
        {number('#4CC9F0', '93%', 'of cut accounts saw delivery complaints rising 3 or more weeks before the cut.', 'Compared with accounts heading for growth')}
      </div>
    </div></section>

    <section class="pb-sec pb-dark"><div class="pb-in pb-window">
      <div class="pb-window__copy">
        <div class="pb-eyebrow">02 &middot; The lead finding</div>
        <h2>Before a cut, contact was spread wider.</h2>
        <p>20 of the 22 accounts heading for a cut sat below the growth median. The accounts that cut were larger, multi-service accounts, so part of the gap is size.</p>
        <p>It is not a case for a smaller team. It is a case for hearing everything the client says, across everyone on the account.</p>
      </div>
      {chart}
    </div></section>

    <section class="pb-sec"><div class="pb-in">
      <div class="pb-eyebrow">03 &middot; What&rsquo;s inside</div>
      <h2>Nine findings, the method and <span class="pb-hl">the caveats</span></h2>
      <p class="pb-lede">Every finding passed checks for size, coverage and the influence of any single organisation. Associations, not causes.</p>
      <div class="pb-habits">
        {findings_html}
      </div>
    </div></section>

    <section class="pb-cta"><div class="pb-in">
      <div class="pb-cta__text">
        <h2>Check <span>one account.</span></h2>
        <p>See how spread the client contact is on your biggest account, against what 302 accounts showed. Free, and nothing you enter leaves the page.</p>
      </div>
      <a class="pb-btn" href="/resources/contact-benchmark/">Check your account</a>
    </div></section>

    <div class="pb-sources"><div class="pb-in">
      Source: {CS_SOURCE} Data cut to 15 November 2026. &ldquo;Cut&rdquo; is a client-confirmed partial or full termination; &ldquo;growth&rdquo; is a client-confirmed renewal, new work or expansion.
    </div></div>
    </div>
    {footer_html(2)}
    {js}
    '''
    return page_head('The accounts that cut weren&rsquo;t single-threaded', 2,
                     'Data from 302 agency client accounts: before a cut, contact was spread across more people. '
                     'What clients said mattered more. Get the data paper.',
                     extra_head=css) + body + page_foot()


def render_contact_spread_thanks() -> str:
    """/resources/contact-spread-before-cuts/thank-you/ (depth 3): after a successful signup."""
    body = f'''
    {nav_html(3)}
    <section class="kz-section-tight" style="min-height:60vh;display:flex;align-items:center;justify-content:center;padding:80px 0;">
      <div style="max-width:560px;width:100%;text-align:center;">
        <div class="kz-trial-badge" style="justify-content:center;"><span class="dot"></span>Your paper is ready</div>
        <h1 class="kz-h1" style="margin-top:18px;font-size:34px;">Thanks. The data paper opened in a new tab.</h1>
        <p class="kz-lede" style="margin-top:16px;">
          If it didn&rsquo;t open, download it below. Next, check how spread the client contact is on
          one of your own accounts.
        </p>
        <div style="margin-top:28px;display:flex;gap:12px;justify-content:center;flex-wrap:wrap;">
          <a class="kz-btn kz-btn-yellow" href="{CS_PDF}" target="_blank" rel="noopener">Download the paper</a>
          <a class="kz-btn kz-btn-ghost" href="/resources/contact-benchmark/">Check your account</a>
          <a class="kz-btn kz-btn-ghost" href="mailto:hello@kaizan.ai" data-book-call>Book a demo</a>
        </div>
      </div>
    </section>
    {footer_html(3)}
    '''
    return page_head('Your data paper is ready', 3, 'The Kaizan data paper is ready to download.',
                     extra_head='<meta name="robots" content="noindex">') + body + page_foot()


def render_contact_benchmark() -> str:
    """/resources/contact-benchmark/ (depth 2): a self-assessment against the research medians.
    Runs in the browser only (assets/js/contact-benchmark.js); nothing is stored or sent."""
    css = f'<link rel="stylesheet" href="{relpath(2)}assets/css/contact-benchmark.css{asset_v("assets/css/contact-benchmark.css")}">'
    js = f'<script defer src="{relpath(2)}assets/js/contact-benchmark.js{asset_v("assets/js/contact-benchmark.js")}"></script>'
    body = f'''
    {nav_html(2, active='Resources')}
    <main class="kzb">
      <div class="kzb-card">
        <div class="kzb-eb">Kaizan research &middot; Self-assessment</div>
        <h1>How spread is the contact on <span>your account?</span></h1>
        <p class="kzb-lede">Pick one client account. Enter roughly how many client emails and meetings each person on your team had with the client in the last 8 weeks. See how much the busiest person carries, against what 302 accounts showed.</p>
        <div class="kzb-grid">
          <div class="kzb-panel">
            <label class="kzb-label">Client contacts per agency person, last 8 weeks</label>
            <div id="kzb-people"></div>
            <div class="kzb-row kzb-actions"><button class="kzb-btn kzb-btn-alt" id="kzb-add" type="button">Add a person</button><button class="kzb-btn kzb-btn-alt" id="kzb-ex" type="button">Load an example</button></div>
          </div>
          <div class="kzb-panel kzb-coral">
            <div class="kzb-eb">Busiest person&rsquo;s share</div>
            <div class="kzb-big" id="kzb-share">0%</div>
            <div class="kzb-scale" aria-hidden="true">
              <div class="kzb-mk" style="left:48%"><b>48% before a cut</b></div>
              <div class="kzb-mk kzb-mk-up" style="left:59%"><b>59% before growth</b></div>
              <div class="kzb-you" id="kzb-you" style="left:0%"></div>
            </div>
            <p id="kzb-read" class="kzb-read" aria-live="polite">Add the contacts for each person to see your result.</p>
          </div>
        </div>
        <div class="kzb-panel kzb-green kzb-check">
          <div class="kzb-eb">The signals that mattered more</div>
          <p>In the same research, what clients said separated cuts from growth more clearly than who they spoke to. Tick what is true of this account in the last 8 weeks.</p>
          <label class="kzb-chk"><input type="checkbox" id="kzb-c1"> Risk, worry or dissatisfaction came up in a large share of what the client said</label>
          <label class="kzb-chk"><input type="checkbox" id="kzb-c2"> Delivery complaints came up more than once, from more than one person</label>
          <label class="kzb-chk"><input type="checkbox" id="kzb-c3"> Nobody on the team has seen everything the client raised with everyone else</label>
          <div class="kzb-out" id="kzb-adv" aria-live="polite">Nothing ticked. Keep reading what clients say every week, not just who is in contact.</div>
        </div>
        <p class="kzb-src">Source: {CS_SOURCE} Medians over the 8 weeks before a client-confirmed cut (22 accounts) or growth (48 accounts). Cut accounts were larger, multi-service accounts, so the gap is partly an account-size effect. This is a comparison with the research, not a risk score or a prediction. Nothing you enter leaves this page.</p>
        <div class="kzb-foot"><a class="kzb-btn" href="/resources/contact-spread-before-cuts/">Get the full data paper</a></div>
      </div>
    </main>
    {footer_html(2)}
    {js}
    '''
    return page_head('Client contact self-assessment', 2,
                     'Check how spread the client contact is on one of your accounts, against what 302 agency '
                     'client accounts showed before a cut and before growth.',
                     extra_head=css) + body + page_foot()


def render_white_paper_confirmation() -> str:
    """/white-paper-confirmation/ - where the CARE white paper lead form
    (assets/js/white-paper.js, on /resources/white-paper/) sends the visitor after a
    successful HubSpot submission, instead of showing the inline success
    state on the form itself."""
    body = f'''
    {nav_html(1)}

    <section class="kz-section-tight" style="min-height:60vh;display:flex;align-items:center;justify-content:center;padding:80px 0;">
      <div style="max-width:520px;width:100%;text-align:center;">
        <div class="kz-trial-badge" style="justify-content:center;"><span class="dot"></span>On its way</div>
        <h1 class="kz-h1" style="margin-top:18px;font-size:34px;">Thanks, check your inbox.</h1>
        <p class="kz-lede" style="margin-top:16px;">
          We&rsquo;ve sent the Client Service Benchmark 2026 to your email address, it should land in
          the next few minutes. If it didn&rsquo;t open in a new tab, you can download it below.
        </p>
        <div style="margin-top:28px;display:flex;gap:12px;justify-content:center;flex-wrap:wrap;">
          <a class="kz-btn kz-btn-yellow" href="/assets/white-paper/kaizan-white-paper.pdf" target="_blank" rel="noopener">Download the Client Service Benchmark 2026</a>
          <a class="kz-btn kz-btn-ghost" href="/">Back to homepage</a>
        </div>
      </div>
    </section>

    {footer_html(1)}
    '''
    return page_head('Thanks for downloading', 1,
                     "The Client Service Benchmark 2026 is on its way to your inbox.",
                     extra_head='<meta name="robots" content="noindex">') + body + page_foot()


# ─────────────────────────────────────────────────────────────────────
# POLICIES - versioned legal documents (Privacy / Licence / Cookies).
# Source of truth: content/policies/<slug>/<YYYY-MM-DD>.html, one file per
# version, filename = the date that version took effect. The newest file
# becomes the live page at /<slug>/; every file also gets a dated archive
# page at /<slug>/<date>/. See content/policies/README.md.
# ─────────────────────────────────────────────────────────────────────

POLICIES = [
    dict(slug='privacy-policy', title='Privacy Policy',
         desc='How Kaizan Limited collects, uses and protects your personal data.'),
    dict(slug='license-agreement', title='Licence Agreement',
         desc='The terms on which Kaizan Limited supplies the Kaizan software.'),
    dict(slug='cookie-policy', title='Cookie Policy',
         desc='The cookies Kaizan uses on its website and app, and how to manage them.'),
    dict(slug='data-processing-agreement', title='Data Processing Agreement',
         desc='How Kaizan processes personal data on behalf of its customers.'),
]


def _policy_date(iso: str) -> str:
    """'2025-10-01' → '1 October 2025'."""
    from datetime import date
    d = date.fromisoformat(iso)
    return f'{d.day} {d.strftime("%B %Y")}'


def load_policy_versions(slug: str) -> list[dict]:
    """All versions of a policy, newest first."""
    folder = ROOT / 'content' / 'policies' / slug
    return [dict(date=f.stem, body=f.read_text(encoding='utf-8'))
            for f in sorted(folder.glob('????-??-??.html'), reverse=True)]


def _policy_pdf_name(slug: str, date: str) -> str | None:
    """Site-relative filename of a version's PDF, if one was committed
    alongside the HTML source (content/policies/<slug>/<date>.pdf)."""
    if (ROOT / 'content' / 'policies' / slug / f'{date}.pdf').exists():
        return f'kaizan-{slug}-{date}.pdf'
    return None


def _policy_pdf_button(slug: str, date: str, p: str) -> str:
    pdf = _policy_pdf_name(slug, date)
    if not pdf:
        return ''
    return (f'<div class="kz-policy-actions">'
            f'<a class="kz-btn kz-btn-ghost kz-btn-pdf" href="{p}{slug}/{pdf}" download>'
            f'Download PDF <span class="arr">↓</span></a></div>')


def render_policy(pol: dict, version: dict, versions: list[dict], dated: bool) -> str:
    """One policy page. The live page (/<slug>/, depth 1) shows the newest
    version; dated archive pages (/<slug>/<date>/, depth 2) show each version,
    with a banner and noindex when it is no longer the current one."""
    depth = 2 if dated else 1
    p = relpath(depth)
    is_latest = version['date'] == versions[0]['date']

    banner = '' if is_latest else f'''
        <div class="kz-policy-banner">
          You are reading an archived version of this document, last updated
          {_policy_date(version['date'])}.
          <a href="{p}{pol['slug']}/">Read the current version →</a>
        </div>'''

    items = []
    for v in versions:
        href = f'{p}{pol["slug"]}/' if v is versions[0] else f'{p}{pol["slug"]}/{v["date"]}/'
        here = ' aria-current="page"' if v['date'] == version['date'] else ''
        tag = ' <span class="kz-policy-tag">Current</span>' if v is versions[0] else ''
        v_pdf = _policy_pdf_name(pol['slug'], v['date'])
        pdf_link = (f' · <a class="kz-policy-pdf-link" href="{p}{pol["slug"]}/{v_pdf}">PDF</a>'
                    if v_pdf else '')
        items.append(f'<li><a href="{href}"{here}><time datetime="{v["date"]}">'
                     f'{_policy_date(v["date"])}</time></a>{tag}{pdf_link}</li>')
    versions_html = f'''
        <div class="kz-policy-versions" id="version-history">
          <h2>Version history</h2>
          <p>Earlier versions of this document stay available, so you can see
             exactly what applied on a given date.</p>
          <ul>{''.join(items)}</ul>
        </div>'''

    body = f'''
    {nav_html(depth)}
    <article class="kz-policy">
      <div class="kz-policy-inner">
        <div class="kz-eyebrow">Legal</div>
        <h1 class="kz-post-title">{E(pol['title'])}</h1>
        <p class="kz-policy-meta">Last updated
          <time datetime="{version['date']}">{_policy_date(version['date'])}</time>
          · <a href="#version-history">Version history</a></p>
        {_policy_pdf_button(pol['slug'], version['date'], p)}
        {banner}
        <div class="kz-policy-body">
{version['body']}
        </div>
        {versions_html}
      </div>
    </article>
    {footer_html(depth)}
    '''
    title = pol['title'] if is_latest else f'{pol["title"]}, {_policy_date(version["date"])}'
    # Archive pages shouldn't compete with the live page in search results.
    extra_head = '<meta name="robots" content="noindex">' if dated else ''
    return page_head(title, depth, pol['desc'], extra_head=extra_head) + body + page_foot()


def write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')
    print(f'  wrote {path.relative_to(ROOT)}')


def _remove_page(directory: Path):
    """Delete a generated page directory so a disabled page stops being served.
    Keeps build output in sync with the source (no stale pages left behind)."""
    import shutil
    if directory.exists():
        shutil.rmtree(directory)
        print(f'  removed {directory.relative_to(ROOT)}/')


def render_redirect(target: str) -> str:
    """A tiny redirect stub for a legacy URL. Meta-refresh + JS forward, plus a
    canonical to the target so search engines consolidate ranking onto it."""
    canon = f'https://kaizan.ai{target}'
    return (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">\n'
        '<title>Redirecting…</title>\n'
        f'<link rel="canonical" href="{E(canon)}">\n'
        f'<meta http-equiv="refresh" content="0; url={E(target)}">\n'
        f'<script>location.replace({json.dumps(target)})</script>\n'
        '</head><body>\n'
        f'<p>This page has moved to <a href="{E(target)}">{E(target)}</a>.</p>\n'
        '</body></html>\n'
    )


def _prune_stale_redirect_stubs(redirects: dict):
    """Delete redirect stub pages whose URL is no longer in tools/redirects.json, and the
    folders they leave empty. Without this, removing a redirect from the map left its stub
    (and folder) in the repo for ever. /us/ is skipped: build_us_locale() rebuilds it."""
    import os
    wanted = {ROOT / old.strip('/') / 'index.html' for old in redirects}
    skip = {'.git', 'assets', 'content', 'tools', 'us', '.github', '.claude'}
    removed = 0
    for dirpath, dirnames, filenames in os.walk(ROOT, topdown=True):
        if Path(dirpath) == ROOT:
            dirnames[:] = [d for d in dirnames if d not in skip]
        if 'index.html' not in filenames:
            continue
        f = Path(dirpath) / 'index.html'
        if f == ROOT / 'index.html' or f in wanted:
            continue
        head = f.read_text(encoding='utf-8', errors='ignore')[:600]
        if '<title>Redirecting…</title>' not in head or 'http-equiv="refresh"' not in head:
            continue
        f.unlink()
        removed += 1
        d = f.parent
        while d != ROOT and not any(d.iterdir()):
            d.rmdir()
            d = d.parent
    if removed:
        print(f'  ({removed} stale redirect stub(s) removed)')


def write_redirects():
    """Generate redirect stub pages for legacy (pre-migration) URLs so they no
    longer 404. Map lives in tools/redirects.json ({old_path: new_url})."""
    map_file = Path(__file__).resolve().parent / 'redirects.json'
    if not map_file.exists():
        return
    redirects = json.loads(map_file.read_text(encoding='utf-8'))
    _prune_stale_redirect_stubs(redirects)
    written = skipped = 0
    for old, new in redirects.items():
        dest = ROOT / old.strip('/') / 'index.html'
        # never clobber a real generated page, but refresh an existing stub so a changed
        # target (e.g. a renamed blog post) takes effect
        if dest.exists() and 'http-equiv="refresh"' not in dest.read_text(encoding='utf-8'):
            skipped += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(render_redirect(new), encoding='utf-8')
        written += 1
    print(f'  ({written} redirect stub(s) written, {skipped} skipped - real page exists)')
    write_cloudflare_redirects(redirects)


def write_cloudflare_redirects(redirects: dict):
    """tools/cloudflare/bulk-redirects.csv: every redirect in tools/redirects.json (UK and
    /us/, with and without the trailing slash) as a Cloudflare Bulk Redirects row, so the site
    can serve real 301s instead of meta-refresh stubs. See tools/cloudflare/README.md.
    Columns: source_url, target_url, status_code, preserve_query_string, include_subdomains,
    subpath_matching, preserve_path_suffix."""
    rows = []
    def add(src: str, dst: str):
        for variant in (src.rstrip('/'), src.rstrip('/') + '/'):
            rows.append(f'kaizan.ai{variant},{SITE_ORIGIN}{dst},301,FALSE,FALSE,FALSE,FALSE')
    for old, new in sorted(redirects.items()):
        add(old, new)
        add('/us' + old, '/us' + new)
    # GitHub Pages also serves every page at <path>/index.html; the homepage ones are listed
    # here and nested ones are covered by the wildcard rule in the README.
    rows.append(f'kaizan.ai/index.html,{SITE_ORIGIN}/,301,FALSE,FALSE,FALSE,FALSE')
    rows.append(f'kaizan.ai/us/index.html,{SITE_ORIGIN}/us/,301,FALSE,FALSE,FALSE,FALSE')
    out = Path(__file__).resolve().parent / 'cloudflare' / 'bulk-redirects.csv'
    out.parent.mkdir(exist_ok=True)
    out.write_text('\n'.join(rows) + '\n', encoding='utf-8')
    print(f'  (cloudflare/bulk-redirects.csv: {len(rows)} rows)')


# ── US "Book a call" popup ─────────────────────────────────────────────
# On /us/ every booking CTA (anything that linked to /demo/) opens this popup
# form instead of the Calendly interstitial. Same Mailchimp audience and card
# styling as the 14-day trial form; assets/js/book-call.js submits via JSONP and
# sends the visitor to /us/book-demo-confirmation/. Without JS the links still
# fall back to /us/demo/.
# UK and /us/ share the audience but use separate form instances (f_id).
BC_MC_BASE = ('https://kaizan.us6.list-manage.com/subscribe/post'
              '?u=b61e5cb1cebf0c30b44ebb455&id=1ea9163949&f_id=')
BC_LOCALES = {
    'uk': dict(f_id='0005efe5f0', tags='3789740,3789536', confirm='/book-demo-confirmation/',
               privacy='/privacy-policy/', phone='07700 900000'),
    'us': dict(f_id='0006efe5f0', tags='3789741,3789550', confirm='/us/book-demo-confirmation/',
               privacy='/us/privacy-policy/', phone='(555) 555-0100'),
}


_BOOKING_MAILTO_RE = re.compile(
    r'<a\b(?![^>]*data-book-call)([^>]*href="mailto:hello@kaizan\.ai[^"]*"[^>]*)>((?:(?!</a>).)*?\b(?:book|schedule)\b[^<]*?\b(?:demo|kickoff|call)\b(?:(?!</a>).)*?)</a>',
    re.I | re.S)


def mark_booking_mailtos(html: str) -> str:
    """Plain mailto booking links ("Book a demo", "Book a kickoff call") open the same
    "Book a call" popup as the buttons; the mailto stays as the no-JS fallback.
    Contact links (address shown as text, nav "Contact") are left alone."""
    return _BOOKING_MAILTO_RE.sub(lambda m: f'<a data-book-call {m.group(1)}>{m.group(2)}</a>', html)


_BOOK_CALL_BLOCK_RE = re.compile(
    r'<div class="kz-bc" data-book-call-modal.*?<script defer src="/assets/(?:dist/)?js/book-call\.js[^"]*"></script>\n?',
    re.S)


def book_call_inject(html: str, locale: str) -> str:
    """Append the popup + its script to a page (UK root or /us/ mirror).

    Idempotent: any popup already in the page is removed first. Hand-written pages that are tracked
    as source (e.g. resources/white-paper/) are re-processed on every build, so without this each
    build added another copy (the white paper page had 58) and the /us/ mirror kept the UK popup."""
    html = _BOOK_CALL_BLOCK_RE.sub('', html)
    html = mark_booking_mailtos(html)
    return html.replace(
        '</body>',
        book_call_modal_html(locale) + '\n'
        f'<script defer src="/assets/js/book-call.js{asset_v("assets/js/book-call.js")}"></script>\n'
        '</body>', 1)


def book_call_modal_html(locale: str = 'us') -> str:
    cfg = BC_LOCALES[locale]
    BC_MC_POST = BC_MC_BASE + cfg['f_id']
    BC_MC_JSON = BC_MC_POST.replace('/subscribe/post?', '/subscribe/post-json?')
    BC_MC_TAGS = cfg['tags']
    BC_CONFIRM_PATH = cfg['confirm']
    heard = '\n'.join(f'<option value="{E(o)}">{E(o)}</option>' for o in TRIAL_HEARD_OPTIONS)
    utm = '\n'.join(f'<input type="hidden" name="{tag}" value="" data-utm="{param}">'
                    for tag, param in TRIAL_UTM_FIELDS)
    arrow = ('<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
             'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
             '<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>')
    return f'''<div class="kz-bc" data-book-call-modal hidden role="dialog" aria-modal="true" aria-labelledby="kz-bc-title">
  <div class="kz-bc-backdrop" data-bc-close></div>
  <div class="kz-bc-dialog">
    <div class="kz-trial kz-bc-card">
      {TRIAL_SIGNAL_SVG}
      <button type="button" class="kz-bc-x" data-bc-close aria-label="Close">&times;</button>
      <form class="kz-trial-form" action="{E(BC_MC_POST)}" data-mc-json="{E(BC_MC_JSON)}"
            data-confirm="{BC_CONFIRM_PATH}" method="post" target="_blank">
        <h2 class="kz-trial-title" id="kz-bc-title">Book a call</h2>
        <div class="kz-trial-fields">
          <div class="kz-trial-row">
            <div class="kz-trial-field">
              <label for="bc-FNAME">First name <span class="req" aria-hidden="true">*</span></label>
              <input id="bc-FNAME" name="FNAME" type="text" placeholder="Jamie" autocomplete="given-name" required>
            </div>
            <div class="kz-trial-field">
              <label for="bc-LNAME">Last name <span class="req" aria-hidden="true">*</span></label>
              <input id="bc-LNAME" name="LNAME" type="text" placeholder="Rivera" autocomplete="family-name" required>
            </div>
          </div>
          <div class="kz-trial-row">
            <div class="kz-trial-field">
              <label for="bc-EMAIL">Work email <span class="req" aria-hidden="true">*</span></label>
              <input id="bc-EMAIL" name="EMAIL" type="email" placeholder="you@company.com" autocomplete="email" required>
            </div>
            <div class="kz-trial-field">
              <label for="bc-PHONE">Phone number <span class="req" aria-hidden="true">*</span></label>
              <input id="bc-PHONE" name="PHONE" type="tel" placeholder="{cfg['phone']}" autocomplete="tel" required>
            </div>
          </div>
          <div class="kz-trial-row">
            <div class="kz-trial-field">
              <label for="bc-COMPNAME">Company name <span class="req" aria-hidden="true">*</span></label>
              <input id="bc-COMPNAME" name="COMPNAME" type="text" placeholder="Acme &amp; Co." autocomplete="organization" required>
            </div>
            <div class="kz-trial-field">
              <label for="bc-JOBT">Job title <span class="req" aria-hidden="true">*</span></label>
              <input id="bc-JOBT" name="JOBT" type="text" placeholder="Head of Client Services" autocomplete="organization-title" required>
            </div>
          </div>
          <div class="kz-trial-field">
            <label for="bc-MMERGE12">How did you hear about us?</label>
            <select id="bc-MMERGE12" name="MMERGE12">
              <option value="">Select an option</option>
              {heard}
            </select>
          </div>
        </div>
        {utm}
        <div hidden><input type="hidden" name="tags" value="{BC_MC_TAGS}"></div>
        <div style="position:absolute;left:-5000px;" aria-hidden="true">
          <input type="text" name="{TRIAL_MC_HONEYPOT}" tabindex="-1" value="">
        </div>
        <button type="submit" name="subscribe" class="kz-trial-submit">Book a call {arrow}</button>
        <p class="kz-trial-msg" data-bc-msg role="status" aria-live="polite"></p>
        <p class="kz-trial-legal">
          By submitting your details to Kaizan you are showing interest in our product and so we may
          contact you about booking a call and about our product and services. Please review our
          <a href="{cfg['privacy']}">Privacy Policy</a> for how we use your information.
        </p>
      </form>
    </div>
  </div>
</div>'''


def render_book_demo_confirmation() -> str:
    """/book-demo-confirmation/ - where the "Book a call" popup sends the
    visitor after a successful submit. Built at the UK root (/book-demo-confirmation/) and mirrored
    into /us/ by build_us_locale()."""
    body = f'''
    {nav_html(1)}

    <section class="kz-section-tight" style="min-height:60vh;display:flex;align-items:center;justify-content:center;padding:80px 0;">
      <div style="max-width:520px;width:100%;text-align:center;">
        <div class="kz-trial-badge" style="justify-content:center;"><span class="dot"></span>You&rsquo;re in</div>
        <h1 class="kz-h1" style="margin-top:18px;width:min(900px, calc(100vw - 2 * var(--kz-gutter)));position:relative;left:50%;transform:translateX(-50%);">Thanks, we&rsquo;ll be in touch shortly.</h1>
        <p class="kz-lede" style="margin-top:16px;">
          We&rsquo;ve got your details and someone from the team will reach out to get a time
          in the diary for your call.
        </p>
        <div style="margin-top:28px;">
          <a class="kz-btn kz-btn-yellow" href="/">Back to homepage</a>
        </div>
      </div>
    </section>

    {footer_html(1)}
    '''
    return page_head('Call request received', 1,
                     "Thanks, we've got your details and will be in touch to arrange your call.",
                     extra_head='<meta name="robots" content="noindex">') + body + page_foot()


# ── US locale ──────────────────────────────────────────────────────────
# The UK site is the default (root). After it's built we mirror every page
# into /us/ with US spelling, the US booking link, the US legal entity, and
# self-canonical + hreflang tags so each market is independently indexable.

SITE_ORIGIN = 'https://kaizan.ai'

# US-only trial-form config: a separate Mailchimp embed instance (f_id) and
# tag IDs, so US leads route differently downstream from UK ones.
US_TRIAL_MC_F_ID = '0018efe5f0'
US_TRIAL_TAGS = '3789549,3789550'

# en-GB → en-US spelling (base forms; -ing/-ed/-ation variants listed explicitly
# where they occur). Applied to visible text only, case-preserving.
US_SPELLING = {
    'neighbour': 'neighbor', 'neighbours': 'neighbors', 'scepticism': 'skepticism',
    'optimise': 'optimize', 'optimised': 'optimized', 'optimising': 'optimizing',
    'optimisation': 'optimization', 'optimises': 'optimizes',
    'organise': 'organize', 'organised': 'organized', 'organising': 'organizing',
    'organisation': 'organization', 'organisations': 'organizations', 'organisational': 'organizational',
    'personalise': 'personalize', 'personalised': 'personalized', 'personalising': 'personalizing',
    'personalisation': 'personalization',
    'prioritise': 'prioritize', 'prioritised': 'prioritized', 'prioritising': 'prioritizing',
    'recognise': 'recognize', 'recognised': 'recognized', 'recognising': 'recognizing',
    'analysable': 'analyzable', 'internalise': 'internalize', 'internalised': 'internalized',
    'internalising': 'internalizing',
    'analyse': 'analyze', 'analysed': 'analyzed', 'analysing': 'analyzing',
    'maximise': 'maximize', 'maximised': 'maximized', 'maximising': 'maximizing',
    'minimise': 'minimize', 'minimised': 'minimized', 'minimising': 'minimizing',
    'standardise': 'standardize', 'standardised': 'standardized', 'standardising': 'standardizing',
    'standardisation': 'standardization',
    'categorise': 'categorize', 'categorised': 'categorized',
    'summarise': 'summarize', 'summarised': 'summarized', 'summarising': 'summarizing',
    'summarisation': 'summarization', 'visualising': 'visualizing', 'visualisation': 'visualization',
    'revolutionising': 'revolutionizing',
    'utilise': 'utilize', 'utilised': 'utilized', 'utilising': 'utilizing', 'utilisation': 'utilization',
    'specialise': 'specialize', 'specialised': 'specialized', 'specialising': 'specializing',
    'realise': 'realize', 'realised': 'realized', 'realising': 'realizing',
    'emphasise': 'emphasize', 'emphasised': 'emphasized',
    'customise': 'customize', 'customised': 'customized', 'customising': 'customizing',
    'customisation': 'customization',
    'centralise': 'centralize', 'centralised': 'centralized',
    'capitalise': 'capitalize', 'capitalised': 'capitalized',
    'colour': 'color', 'colours': 'colors', 'coloured': 'colored',
    'behaviour': 'behavior', 'behaviours': 'behaviors', 'behavioural': 'behavioral',
    'favour': 'favor', 'favourite': 'favorite', 'favourable': 'favorable', 'favoured': 'favored',
    'labour': 'labor', 'honour': 'honor', 'honoured': 'honored',
    'centre': 'center', 'centres': 'centers', 'centred': 'centered',
    'licence': 'license', 'licences': 'licenses',
    'defence': 'defense', 'offence': 'offense',
    'programme': 'program', 'programmes': 'programs',
    'catalogue': 'catalog', 'catalogues': 'catalogs',
    'fulfil': 'fulfill', 'fulfilment': 'fulfillment', 'enrolment': 'enrollment',
    'travelled': 'traveled', 'travelling': 'traveling',
    'cancelled': 'canceled', 'cancelling': 'canceling',
    'modelling': 'modeling', 'modelled': 'modeled',
    'labelled': 'labeled', 'labelling': 'labeling',
    'grey': 'gray', 'whilst': 'while', 'amongst': 'among',
    'judgement': 'judgment', 'acknowledgement': 'acknowledgment',
    'anonymised': 'anonymized', 'prioritisation': 'prioritization', 'prioritises': 'prioritizes',
    'categorising': 'categorizing', 'categorisation': 'categorization',
    'commoditised': 'commoditized', 'monetised': 'monetized', 'monetisation': 'monetization',
    'diarisation': 'diarization', 'decentralised': 'decentralized', 'globalisation': 'globalization',
    'strategising': 'strategizing', 'humanise': 'humanize', 'practising': 'practicing',
    'contextualise': 'contextualize', 'rationalise': 'rationalize', 'materialised': 'materialized',
    'revolutionised': 'revolutionized', 'revolutionise': 'revolutionize', 'familiarise': 'familiarize',
    'annualise': 'annualize', 'annualised': 'annualized', 'penalise': 'penalize', 'penalised': 'penalized',
    'towards': 'toward', 'customisable': 'customizable',
    'parallelised': 'parallelized', 'parallelise': 'parallelize', 'parallelising': 'parallelizing',
    'organiser': 'organizer', 'organisers': 'organizers',
    'normalised': 'normalized', 'normalise': 'normalize', 'normalising': 'normalizing', 'normalisation': 'normalization',
    'reorganisation': 'reorganization', 'reorganisations': 'reorganizations', 'reorganised': 'reorganized',
    '1-2-1s': 'one-on-ones', '1-2-1': 'one-on-one',
    'enquiries': 'inquiries', 'enquiry': 'inquiry', 'hoover up': 'vacuum up',
    'neighbour': 'neighbor', 'neighbours': 'neighbors', 'scepticism': 'skepticism',
}
_US_SPELL_RE = re.compile(r'\b(' + '|'.join(sorted(US_SPELLING, key=len, reverse=True)) + r')\b', re.I)


def _match_case(src: str, repl: str) -> str:
    if src.isupper():   return repl.upper()
    if src[:1].isupper(): return repl.capitalize()
    return repl


def us_spell(text: str) -> str:
    return _US_SPELL_RE.sub(lambda m: _match_case(m.group(0), US_SPELLING[m.group(0).lower()]), text)


_MONTHS = 'January|February|March|April|May|June|July|August|September|October|November|December'
_UK_DATE_RE = re.compile(r'\b(\d{1,2})(?:st|nd|rd|th)? (' + _MONTHS + r') (\d{4})\b')


def us_dates(html: str) -> str:
    """'29 October 2026' -> 'October 29, 2026' in visible text (never inside tags/scripts)."""
    parts = re.split(r'(<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>)', html, flags=re.S | re.I)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r'>([^<]+)<', lambda m: '>' + _UK_DATE_RE.sub(r'\2 \1, \3', m.group(1)) + '<', parts[i])
    return ''.join(parts)


_US_BLOG_LINK_RE = re.compile(
    r'(<a\b[^>]*?\bhref=")https://(?:www\.)?kaizan\.ai(?:/((?:pricing|product|integrations|security|faq|14-day-free-trial|white-paper|resources|blog|for|demo|about|'
    r'customers|case-studies|knowledge-hub|hall-of-fame|referral-partners|client-success-software|care-framework|privacy-policy)[^"]*))?/?"')


def us_blog_links(html: str) -> str:
    """Blog bodies link to https://kaizan.ai/<page>/ (UK). On the /us/ mirror, point body <a> links
    at /us/ (head <link rel=alternate/canonical> tags are handled separately and left alone)."""
    def sub(m):
        rest = m.group(2) or ''
        return m.group(1) + SITE_ORIGIN + '/us/' + rest + '"'
    return _US_BLOG_LINK_RE.sub(sub, html)


def _spell_text_nodes(html: str) -> str:
    # Transform visible text only; never touch <script>/<style> contents.
    parts = re.split(r'(<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>)', html, flags=re.S | re.I)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r'>([^<]+)<', lambda m: '>' + us_spell(m.group(1)) + '<', parts[i])
    # Also transform meta description / og:description content (attributes).
    parts_joined = ''.join(parts)
    parts_joined = re.sub(r'(name="description" content=")([^"]*)(")',
                          lambda m: m.group(1) + us_spell(m.group(2)) + m.group(3), parts_joined)
    parts_joined = re.sub(r'(name="keywords" content=")([^"]*)(")',
                          lambda m: m.group(1) + us_spell(m.group(2)) + m.group(3), parts_joined)
    parts_joined = re.sub(r'(property="article:tag" content=")([^"]*)(")',
                          lambda m: m.group(1) + us_spell(m.group(2)) + m.group(3), parts_joined)
    parts_joined = re.sub(r'(\balt=")([^"]*)(")',
                          lambda m: m.group(1) + us_spell(m.group(2)) + m.group(3), parts_joined)
    for attr in ('property="og:description"', 'property="og:title"',
                 'name="twitter:description"', 'name="twitter:title"'):
        parts_joined = re.sub(r'(' + attr + r' content=")([^"]*)(")',
                              lambda m: m.group(1) + us_spell(m.group(2)) + m.group(3), parts_joined)
    return parts_joined


def _hreflang_block(path: str) -> str:
    return (f'<link rel="alternate" hreflang="en-GB" href="{SITE_ORIGIN}{path}">'
            f'<link rel="alternate" hreflang="en-US" href="{SITE_ORIGIN}/us{path if path != "/" else "/"}">'
            f'<link rel="alternate" hreflang="x-default" href="{SITE_ORIGIN}{path}">')


_LD_KINDS = {'/case-studies/': 'CollectionPage', '/knowledge-hub/': 'CollectionPage',
             '/resources/': 'CollectionPage', '/blog/': 'CollectionPage'}


def _inject_default_schema(html: str, path: str) -> str:
    """JSON-LD for indexable pages that don't build their own: a WebPage (or
    CollectionPage) node, plus SoftwareApplication on the product landing page.
    Pages with no publish date carry no dateModified; policies carry their
    'Last updated' date."""
    if not _indexable(html, path) or 'application/ld+json' in html:
        return html
    m = re.search(r'rel="canonical" href="([^"]+)"', html)
    if not m or m.group(1) != f'{SITE_ORIGIN}{path}':
        return html
    t = re.search(r'<title>(.*?)</title>', html, re.S)
    d = re.search(r'name="description" content="([^"]*)"', html)
    from html import unescape
    name = re.sub(r'\s*·\s*Kaizan\s*$', '', unescape(t.group(1)).strip()) if t else 'Kaizan'
    desc = unescape(d.group(1)) if d else ''
    tm = re.search(r'<time datetime="(\d{4}-\d{2}-\d{2})"', html) if 'kz-policy' in html else None
    nodes = [ld_webpage(name, desc, _LD_KINDS.get(path, 'WebPage'),
                        dateModified=tm.group(1) if tm else None)]
    if path in ('/', '/client-success-software/'):
        nodes.append(ld_software(desc, offers=LD_HOME_OFFER, rating=LD_G2_RATING))
    return html.replace('</head>', ld_script(nodes) + '\n</head>', 1)


def _enrich_page_schema(html: str, path: str) -> str:
    """Adds a BreadcrumbList to every indexable page that lacks one, and a FAQPage to pages with a
    visible .cs-faq accordion that lack one. Works on the page's existing JSON-LD graph, so
    pages that build their own schema keep it; wording is taken from the page itself."""
    if not _indexable(html, path) or path == '/' or 'http-equiv="refresh"' in html:
        return html
    m = re.search(r'<script type="application/ld\+json"([^>]*)>(.*?)</script>', html, re.S)
    if not m:
        return html
    try:
        data = json.loads(m.group(2))
    except ValueError:
        return html
    graph = data.get('@graph')
    if not isinstance(graph, list):
        return html
    types = {t for n in graph for t in (n.get('@type') if isinstance(n.get('@type'), list) else [n.get('@type')])}
    from html import unescape
    added = False
    if 'BreadcrumbList' not in types:
        t = re.search(r'<title>(.*?)</title>', html, re.S)
        name = re.sub(r'\s*·\s*Kaizan\s*$', '', unescape(t.group(1)).strip()) if t else 'Kaizan'
        segs = [x for x in path.split('/') if x]
        trail = [('Home', LD_ROOT + '/')]
        for i, seg in enumerate(segs[:-1], 1):
            sub = '/' + '/'.join(segs[:i]) + '/'
            if not (ROOT / sub.strip('/') / 'index.html').exists():
                continue
            label = (blog.TOPICS.get(seg, (None,))[0] if segs[0] == 'blog' and i == 2 else None) or \
                {'blog': 'Blog', 'resources': 'Resources', 'for': 'Product Guides', 'case-studies': 'Case Studies'}.get(seg) \
                or seg.replace('-', ' ').title()
            trail.append((label, LD_ROOT + sub))
        trail.append((name, LD_PAGE))
        graph.append({'@type': 'BreadcrumbList', '@id': LD_PAGE + '#breadcrumb',
                      'itemListElement': [{'@type': 'ListItem', 'position': i, 'name': n, 'item': u}
                                          for i, (n, u) in enumerate(trail, 1)]})
        added = True
    if 'FAQPage' not in types and 'cs-faq-item' in html:
        pairs = [(_plain_text(q), _plain_text(a)) for q, a in re.findall(
            r'<summary class="cs-faq-summary"><span>(.*?)</span>.*?</summary>\s*<p class="cs-faq-body">(.*?)</p>', html, re.S)]
        if pairs:
            graph.append({'@type': 'FAQPage', '@id': LD_PAGE + '#faq', 'inLanguage': LD_LANG,
                          'mainEntity': ld_faq_entities(pairs)})
            added = True
    if not added:
        return html
    new = '<script type="application/ld+json"' + m.group(1) + '>' + json.dumps(data, ensure_ascii=False) + '</script>'
    return html[:m.start()] + new + html[m.end():]


def _lastmod(path: str, html: str, ledger: dict, today: str) -> str:
    """<lastmod> for a sitemap URL. A page that declares its own dateModified (blog
    posts, JSON-LD) uses that. Every other page uses tools/lastmod.json, which records a
    content hash and the date that hash was first seen, so the date moves only when the
    page's rendered HTML actually changes (cache-busting ?v= hashes are ignored)."""
    m = re.search(r'"dateModified": ?"(\d{4}-\d{2}-\d{2})"', html)
    if m:
        return m.group(1)
    import hashlib
    h = hashlib.md5(re.sub(r'\?v=[0-9a-f]{8}', '', html).encode('utf-8')).hexdigest()[:12]
    rec = ledger.get(path)
    if not rec or rec.get('h') != h:
        rec = ledger[path] = {'h': h, 'd': today}
    return rec['d']


def write_sitemap():
    """sitemap.xml: every indexable, self-canonical page (UK + /us/), with
    hreflang alternates and a lastmod where the page carries a date."""
    from html import escape as esc
    import datetime
    skip = {'room', 'dealroom', 'assets', 'node_modules', 'content', 'tools', '.git', '.github', '.claude'}
    entries = []
    ledger_file = Path(__file__).resolve().parent / 'lastmod.json'
    ledger = json.loads(ledger_file.read_text(encoding='utf-8')) if ledger_file.exists() else {}
    today = datetime.date.today().isoformat()
    for f in sorted(ROOT.rglob('*.html')):
        rel = f.relative_to(ROOT)
        if rel.parts[0] in skip or not all(re.fullmatch(r'[A-Za-z0-9._-]+', x) for x in rel.parts):
            continue
        path = '/' + (str(rel.parent) + '/' if rel.name == 'index.html' and str(rel.parent) != '.'
                      else '' if rel.name == 'index.html' else str(rel))
        html = f.read_text(encoding='utf-8')
        us = path.startswith('/us/') or path == '/us/'
        base = path[3:] if us else path
        if not _indexable(html, base or '/'):
            continue
        m = re.search(r'rel="canonical" href="([^"]+)"', html)
        if not m or m.group(1) != f'{SITE_ORIGIN}{path}':
            continue
        lm = _lastmod(path, html, ledger, today)
        alts = ''
        if 'hreflang=' in html:
            uk_url, us_url = SITE_ORIGIN + (base or '/'), SITE_ORIGIN + '/us' + (base or '/')
            alts = (f'<xhtml:link rel="alternate" hreflang="en-GB" href="{esc(uk_url)}"/>'
                    f'<xhtml:link rel="alternate" hreflang="en-US" href="{esc(us_url)}"/>'
                    f'<xhtml:link rel="alternate" hreflang="x-default" href="{esc(uk_url)}"/>')
        entries.append(f'<url><loc>{esc(SITE_ORIGIN + path)}</loc>'
                       + f'<lastmod>{lm}</lastmod>' + alts + '</url>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + '\n'.join(entries) + '\n</urlset>\n')
    (ROOT / 'sitemap.xml').write_text(xml, encoding='utf-8')
    # The ledger is only saved by CI (which commits it) or with --update-lastmod, so
    # concurrent PRs never fight over it; local builds just read it.
    if os.environ.get('CI') == 'true' or '--update-lastmod' in sys.argv:
        ledger_file.write_text(json.dumps(dict(sorted(ledger.items())), indent=1) + '\n', encoding='utf-8')
    print(f'  (sitemap.xml: {len(entries)} URLs)')


def write_llms_txt():
    """llms.txt: a plain-text map of the site for AI search/answer engines
    (llmstxt.org format). Built from the sitemap so it never drifts; UK pages only."""
    from html import unescape
    urls = re.findall(r'<loc>([^<]+)</loc>', (ROOT / 'sitemap.xml').read_text(encoding='utf-8'))
    pages, posts = [], []
    for u in urls:
        path = u[len(SITE_ORIGIN):]
        if path.startswith('/us/') or path == '/us/':
            continue
        f = ROOT / path.strip('/') / 'index.html' if path != '/' else ROOT / 'index.html'
        html = f.read_text(encoding='utf-8')
        t = re.search(r'<title>(.*?)</title>', html, re.S)
        d = re.search(r'<meta name="description" content="([^"]*)"', html)
        title = unescape(t.group(1)).replace(' · Kaizan', '') if t else path
        line = f'- [{title}]({u})' + (f': {unescape(d.group(1))}' if d else '')
        (posts if path.startswith('/blog/') and path.count('/') == 4 else pages).append(line)
    out = ['# Kaizan', '',
           '> Kaizan is client super intelligence for professional services firms: AI that turns client '
           'conversations and data into early warnings on relationship health, churn risk and growth opportunities.',
           '', '## Key pages', '', *pages, '', '## Blog', '', *posts, '']
    (ROOT / 'llms.txt').write_text('\n'.join(out), encoding='utf-8')
    print(f'  (llms.txt: {len(pages)} pages, {len(posts)} posts)')


# Page-specific US variants of a JSON-LD block (keyed by the script's data-kz-ld
# id), for schema that carries locale-specific facts such as USD prices.
US_LD_BUILDERS: dict = {}
US_LD_BUILDERS['pricing'] = lambda: ld_script(
    [ld_webpage('Pricing', PRICING_DESC)],
    ident='pricing')
_LD_RE = re.compile(r'<script type="application/ld\+json"(?: data-kz-ld="(\w+)")?>(.*?)</script>', re.S)


def _indexable(html: str, path: str) -> bool:
    """True for pages that should carry canonical + hreflang: not noindex,
    not a redirect stub, not the 404."""
    if path == '/404.html' or 'http-equiv="refresh"' in html:
        return False
    return not re.search(r'<meta name="robots" content="[^"]*noindex', html)


def _inject_seo_head(html: str, path: str) -> str:
    """Idempotently give every indexable page a self-canonical and the en-GB /
    en-US / x-default hreflang set. A page whose canonical points elsewhere
    (e.g. a Medium import) is left without hreflang, since search engines
    ignore hreflang on non-self-canonical pages."""
    if not _indexable(html, path):
        return html
    self_url = f'{SITE_ORIGIN}{path}'
    m = re.search(r'rel="canonical" href="([^"]+)"', html)
    if m:
        canon = m.group(1)
    else:
        canon = self_url
        html = html.replace('</title>', f'</title>\n<link rel="canonical" href="{E(self_url)}">', 1)
    if canon == self_url and 'hreflang=' not in html:
        html = html.replace('</title>', '</title>\n' + _hreflang_block(path), 1)
    html = _inject_social_tags(html, canon)
    if 'data-kz-idx' not in html:
        # GitHub Pages also serves every page at <path>/index.html. Send that duplicate
        # URL to the clean one (the Cloudflare rules in tools/cloudflare/ do it server-side).
        html = html.replace('</title>', '</title>\n' + _INDEX_REDIRECT_JS, 1)
    return html


_INDEX_REDIRECT_JS = ('<script data-kz-idx>if(/\\/index\\.html$/.test(location.pathname))'
                      'location.replace(location.pathname.replace(/index\\.html$/,"")+location.search+location.hash)</script>')


def _inject_social_tags(html: str, url: str) -> str:
    """Give a page Open Graph + Twitter title/description tags derived from its own
    <title> (minus the " · Kaizan" suffix) and meta description. Idempotent: a page
    that already sets og:title (blog posts) is left as is."""
    if 'property="og:title"' in html:
        return html
    t = re.search(r'<title>(.*?)</title>', html, re.S)
    if not t:
        return html
    title = re.sub(r'\s*·\s*Kaizan\s*$', '', t.group(1).strip())
    d = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', html)
    tags = ['<meta property="og:type" content="website">',
            '<meta property="og:site_name" content="Kaizan">',
            f'<meta property="og:title" content="{title}">',
            f'<meta property="og:url" content="{E(url)}">',
            '<meta name="twitter:card" content="summary">',
            f'<meta name="twitter:title" content="{title}">']
    if d and d.group(1):
        tags.insert(3, f'<meta property="og:description" content="{d.group(1)}">')
    return html.replace('</title>', '</title>\n' + '\n'.join(tags), 1)


def _ld_us_spell(node):
    if isinstance(node, dict):
        return {k: _ld_us_spell(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_ld_us_spell(v) for v in node]
    if isinstance(node, str) and not node.startswith(('http', '@@')):
        return us_spell(node)
    return node


def _resolve_ld(html: str, path: str, locale: str) -> str:
    """Fill the page-URL / language tokens in JSON-LD for one locale; for /us/ also
    swap in any US-specific builder and apply US spelling to the string values."""
    us = locale == 'us'
    page_url = f'{SITE_ORIGIN}/us{path}' if us else f'{SITE_ORIGIN}{path}'
    root_url = f'{SITE_ORIGIN}/us' if us else SITE_ORIGIN

    def sub(m):
        ident, body = m.group(1), m.group(2)
        if us and ident in US_LD_BUILDERS:
            return US_LD_BUILDERS[ident]().replace(LD_PAGE, page_url).replace(LD_LANG, 'en-US')
        body = body.replace(LD_PAGE, page_url).replace(LD_ROOT, root_url).replace(LD_LANG, 'en-US' if us else 'en-GB')
        if us:
            body = json.dumps(_ld_us_spell(json.loads(body)), ensure_ascii=False)
        attr = f' data-kz-ld="{ident}"' if ident else ''
        return f'<script type="application/ld+json"{attr}>{body}</script>'
    return _LD_RE.sub(sub, html)


def build_us_locale():
    """Mirror every UK page into /us/ with US spelling, booking link, legal
    entity and self-canonical + hreflang. Relative page links resolve within
    /us/ automatically; only assets and the handful of absolute internal links
    (/ , /demo/, /for/) need rewriting."""
    import base64, shutil
    us_dir = ROOT / 'us'
    if us_dir.exists():
        shutil.rmtree(us_dir)


    # 'room': private deal rooms are built separately and never mirrored or given SEO tags.
    skip_top = {'us', 'room', 'dealroom', 'assets', 'node_modules', 'content', 'tools', '.git', '.github', '.claude'}

    def _safe(rel: Path) -> bool:
        # Only real page paths - guards against stray/garbage files in the tree.
        return all(re.fullmatch(r'[A-Za-z0-9._-]+', part) for part in rel.parts)

    pages = [f for f in ROOT.rglob('*.html')
             if f.relative_to(ROOT).parts[0] not in skip_top and _safe(f.relative_to(ROOT))]

    written = 0
    for f in pages:
        rel = f.relative_to(ROOT)
        # URL path for hreflang/canonical: /product/, /, /404.html …
        if rel.name == 'index.html':
            path = '/' + ('' if rel.parent == Path('.') else str(rel.parent).replace('\\', '/') + '/')
        else:
            path = '/' + str(rel).replace('\\', '/')

        html = f.read_text(encoding='utf-8')

        # Hand-written source pages (e.g. the white paper) carry their own header; swap it for
        # the shared nav so they match the rest of the site. Idempotent.
        if 'class="kz-page wp-page"' in html:
            html = re.sub(r'<header class="kz-nav" role="banner">.*?</header>\s*',
                          lambda _m: nav_html(len(rel.parts) - 1, active='Resources').strip() + '\n\n      ',
                          html, count=1, flags=re.S)

        # 1. Self-canonical + hreflang on every indexable UK page (idempotent),
        #    and resolve the JSON-LD URL/language tokens for the UK page itself.
        html = _enrich_page_schema(_inject_default_schema(_inject_seo_head(html, path), path), path)
        uk_html = _resolve_ld(html, path, 'uk')
        uk_html = uk_html.replace('Book time with Glen →', 'Book a call')
        _m = re.match(r'/blog/client-software/([^/]+)/$', path)
        if _m and _m.group(1) in FX_UK_POSTS:
            uk_html = uk_usd_to_gbp(uk_html)
        uk_html = re.sub(r'href="(?:(?:\.\./)*demo/|/demo/|https://kaizan\.ai/demo/)"', 'href="mailto:hello@kaizan.ai" data-book-call', uk_html)
        uk_html = book_call_inject(uk_html, 'uk')
        # Static locale-switch target (site.js still swaps it on load), so the link has
        # text and a real href for crawlers and no-JS visitors.
        uk_html = uk_html.replace('data-locale-switch href="/us/"', f'data-locale-switch href="/us{path}"')
        uk_html = uk_html.replace('<html lang="en">', '<html lang="en-GB">', 1)
        if uk_html != f.read_text(encoding='utf-8'):
            f.write_text(uk_html, encoding='utf-8')

        # Redirect stubs (write_redirects) get their own /us/ stub that points at
        # the /us/ target, rather than a copy of the UK one.
        m = re.search(r'http-equiv="refresh" content="0; url=(/[^"]*)"', html)
        if m and 'Redirecting' in html:
            out = us_dir / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(render_redirect('/us' + m.group(1)), encoding='utf-8')
            written += 1
            continue

        # 2. Build the US version (from the token-bearing html, not the UK-resolved one).
        us = _resolve_ld(html, path, 'us')
        # Assets → root-absolute (shared, no duplication).
        us = re.sub(r'(["\'(])(?:\.\./)*assets/', r'\1/assets/', us)
        # Absolute internal page links → /us-prefixed (home, /demo/, /for/).
        us = us.replace('href="/"', 'href="/us/"')
        us = re.sub(r'href="/(demo|for|referral-partners|blog)(/|")', r'href="/us/\1\2', us)
        # Self-canonical + og:url for the US page.
        us = us.replace(f'rel="canonical" href="{SITE_ORIGIN}',
                        f'rel="canonical" href="{SITE_ORIGIN}/us')
        us = us.replace(f'property="og:url" content="{SITE_ORIGIN}',
                        f'property="og:url" content="{SITE_ORIGIN}/us')
        # About page CTA names the rep it books with - Glen on the UK link,
        # Ray on the US one - so it stays accurate after the link swap above.
        us = us.replace('Book time with Glen →', 'Book a call')
        # US legal entity.
        us = us.replace('Kaizan Ltd.', 'Kaizan Inc.')
        us = us.replace('data-locale-switch href="/us/" hidden>View US site<',
                        f'data-locale-switch href="{path}" hidden>View UK site<')
        # US spelling.
        us = _spell_text_nodes(us)
        if path.startswith('/blog/'):
            us = us_dates(us_blog_links(us)).replace('<meta property="og:locale" content="en_GB">',
                                                      '<meta property="og:locale" content="en_US">')
        # Homepage: drop TradeDoubler from the client-logo belt - the brand
        # isn't well known in the US, so it's stripped from the US marquee.
        if path == '/':
            us = re.sub(
                r'<span class="kz-marquee-item"><span class="kz-marquee-logo"[^>]*>'
                r'<img[^>]*tradedoubler[^>]*></span><span class="sep">✺</span></span>',
                '', us)
        if path in ('/', '/client-success-software/'):
            # US-only trial-form Mailchimp config: a different form instance
            # (f_id) and tag IDs than the UK form, so US signups route and
            # tag distinctly. The UK pages keep the original config.
            us = us.replace(f'f_id={TRIAL_MC_F_ID}', f'f_id={US_TRIAL_MC_F_ID}')
            us = us.replace(f'name="tags" value="{TRIAL_MC_TAGS}"',
                             f'name="tags" value="{US_TRIAL_TAGS}"')
        # US-only persona titles: match the retitled "I am a…" selector labels.
        # UK source keeps its own titles; these rewrites apply to /us/ only.
        # (Upper-case plural runs before singular so it isn't half-matched.)
        for old, new in (
            ('CLIENT SERVICE DIRECTORS',    'HEADS OF CLIENT SERVICES'),
            ('Client Service Directors',    'Heads of Client Services'),
            ('client service directors',    'heads of client services'),
            ('CLIENT SERVICE DIRECTOR',     'HEAD OF CLIENT SERVICES'),
            ('SENIOR LEADERSHIP / DIRECTOR', 'SENIOR LEADERSHIP'),
        ):
            us = us.replace(old, new)
        # US pricing page: swap the mirrored GBP tier cards + footnote for the
        # USD version (lambda replacement avoids re backreference escaping).
        if path == '/pricing/':
            us = re.sub(r'<section class="kzp">.*?</section>',
                        lambda m: us_pricing_section(), us, count=1, flags=re.S)

        # Every booking CTA opens the "Book a call" popup (book-call.js); the
        # href stays as a no-JS mailto fallback.
        us = re.sub(r'href="(?:(?:\.\./)*demo/|/us/demo/|https://kaizan\.ai/(?:us/)?demo/)"',
                    'href="mailto:hello@kaizan.ai" data-book-call', us)
        us = book_call_inject(us, 'us')
        us = us.replace('/assets/playbook/client-health-playbook-uk.pdf', '/assets/playbook/client-health-playbook-us.pdf')
        us = us.replace('data-confirm="/client-health-playbook-confirmation/"', 'data-confirm="/us/client-health-playbook-confirmation/"')
        us = us.replace('data-confirm="/resources/contact-spread-before-cuts/thank-you/"', 'data-confirm="/us/resources/contact-spread-before-cuts/thank-you/"')
        if 'id="pb-form-el"' in us:  # playbook form: US Mailchimp signup form and tag
            us = us.replace(f"f_id={PB_MC['f_id']}", f"f_id={PB_MC_US['f_id']}")
            us = us.replace(f'name="tags" value="{PB_MC["tags"]}"', f'name="tags" value="{PB_MC_US["tags"]}"')
        us = us.replace('<html lang="en-GB">', '<html lang="en-US">', 1).replace('<html lang="en">', '<html lang="en-US">', 1)
        out = us_dir / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(us, encoding='utf-8')
        written += 1

    # Mirror policy PDFs so their (relative) links resolve under /us/ too.
    for pdf in ROOT.rglob('*.pdf'):
        if pdf.relative_to(ROOT).parts[0] in skip_top:
            continue
        dest = us_dir / pdf.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdf, dest)

    print(f'  ({written} US locale page(s) written to /us/)')




def playbooks_sections_html() -> str:
    """Ported 'Playbooks / risk / actions / growth' section. Site font; scroll-synced
    bubble-traveler connectors (assets/js/site.js: initPbConnectors)."""
    return '''<div class="kz-pb" id="sceneRoot">
  <!-- connector A travelers: Playbooks illustration -> One source of truth (left side) -->
  <div class="bubbleTraveler connA" style="background: #2F5FE0; z-index: 1; box-shadow: 0 10px 26px rgba(47,95,224,.4);">
    <span class="travelerLine" style="top: 10px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 18px; right: 16px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connA" style="background: #1FA591; width: 40px; height: 30px; z-index: 1; box-shadow: 0 10px 24px rgba(31,165,145,.4);">
    <span class="travelerLine" style="top: 9px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 16px; right: 14px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connA" style="background: #FFB900; width: 36px; height: 27px; z-index: 1; box-shadow: 0 10px 22px #FFB90066;">
    <span class="travelerLine" style="top: 8px; background: rgba(23,21,17,.55);"></span>
    <span class="travelerLine" style="top: 14px; right: 13px; background: rgba(23,21,17,.4);"></span>
  </div>

  <!-- connector B travelers: One source of truth (left side) -> Every action stays inside Kaizan (right side) -->
  <div class="bubbleTraveler connB" style="background: #1FA591; z-index: 1; box-shadow: 0 10px 24px rgba(31,165,145,.4);">
    <span class="travelerLine" style="top: 10px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 18px; right: 16px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connB" style="background: #7C5CFC; width: 40px; height: 30px; z-index: 1; box-shadow: 0 10px 24px rgba(124,92,252,.4);">
    <span class="travelerLine" style="top: 9px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 16px; right: 14px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connB" style="background: #E8432B; width: 36px; height: 27px; z-index: 1; box-shadow: 0 10px 22px rgba(232,67,43,.4);">
    <span class="travelerLine" style="top: 8px; background: rgba(255,255,255,.75);"></span>
    <span class="travelerLine" style="top: 14px; right: 13px; background: rgba(255,255,255,.55);"></span>
  </div>

  <!-- connector C travelers: Every action stays inside Kaizan -> One view of every client relationship -->
  <div class="bubbleTraveler connC" style="background: #2F5FE0; z-index: 1; box-shadow: 0 10px 26px rgba(47,95,224,.4);">
    <span class="travelerLine" style="top: 10px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 18px; right: 16px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connC" style="background: #E8432B; width: 40px; height: 30px; z-index: 1; box-shadow: 0 10px 24px rgba(232,67,43,.4);">
    <span class="travelerLine" style="top: 9px; background: rgba(255,255,255,.9);"></span>
    <span class="travelerLine" style="top: 16px; right: 14px; background: rgba(255,255,255,.65);"></span>
  </div>
  <div class="bubbleTraveler connC" style="background: #FFB900; width: 36px; height: 27px; z-index: 1; box-shadow: 0 10px 22px #FFB90066;">
    <span class="travelerLine" style="top: 8px; background: rgba(23,21,17,.55);"></span>
    <span class="travelerLine" style="top: 14px; right: 13px; background: rgba(23,21,17,.4);"></span>
  </div>
  <!-- ================= Playbooks that run themselves ================= -->
  <section style="padding: 72px var(--kz-gutter) 96px; overflow: hidden; position: relative; z-index: 2;">
    <div style="max-width: 1240px; margin: 0 auto; display: flex; flex-wrap: wrap; align-items: center; gap: 72px;">

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; flex-direction: column; gap: 24px;">
        <h2 style="margin: 0; font-size: 40px; line-height: 1.15; font-weight: 500; color: #000000; letter-spacing: -0.01em;">The work gets done, without your team doing it</h2>
        <p style="margin: 0; font-size: 17px; line-height: 1.6; color: #4A4639; max-width: 46ch;">Kaizan's AI Helpers sit on every client account, handling the admin that used to eat your week:</p>
        <div style="display: flex; flex-direction: column; gap: 14px; margin-top: 4px;">
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Every call, email and chat captured and summarised</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Follow-ups and replies drafted for your approval</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">CRM and project tools updated automatically</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">QBRs and account briefs ready before you ask</span></div>
        </div>
        <a href="/demo/" style="display: inline-flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 16px; font-weight: 600; color: #171511; border-bottom: 2px solid #FFB900; width: fit-content; padding-bottom: 2px;">Book a demo<svg width="16" height="12" viewBox="0 0 16 12" fill="none"><path d="M1 6H15M15 6L10 1M15 6L10 11" stroke="#171511" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"></path></svg></a>
      </div>

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; justify-content: center;">
        <div id="launchZoneA" style="position: relative; width: 100%; max-width: 540px; height: 460px;">

          <!-- BOLD themed decorative: glow behind the playbook bubble cluster -->
          <div style="position: absolute; left: -40px; top: -10px; width: 300px; height: 240px; background: radial-gradient(circle, #2F5FE0 0%, transparent 70%); opacity: .2; z-index: 0;"></div>

          <div style="position: absolute; left: -10px; top: 10px; width: 170px; height: 120px; background: #2F5FE0; opacity: 0.88; border-radius: 26px 26px 6px 26px; box-shadow: 0 24px 40px rgba(47,95,224,.4); animation: cardFloat 5.5s ease-in-out infinite; z-index: 0; padding: 20px 22px;">
            <span style="display: block; height: 8px; width: 70%; border-radius: 999px; background: rgba(255,255,255,.85); margin-bottom: 12px;"></span>
            <span style="display: block; height: 8px; width: 45%; border-radius: 999px; background: rgba(255,255,255,.6);"></span>
          </div>
          <div style="position: absolute; right: 10px; bottom: -10px; width: 130px; height: 95px; background: #E8432B; opacity: 0.88; border-radius: 24px 24px 24px 6px; box-shadow: 0 20px 34px rgba(232,67,43,.38); animation: cardFloat 4.8s ease-in-out infinite; animation-delay: .5s; z-index: 0; padding: 16px 18px;">
            <span style="display: block; height: 7px; width: 65%; border-radius: 999px; background: rgba(255,255,255,.85); margin-bottom: 10px;"></span>
            <span style="display: block; height: 7px; width: 40%; border-radius: 999px; background: rgba(255,255,255,.6);"></span>
          </div>

          <div style="position: absolute; left: 0; top: 60px; width: 440px; max-width: 100%; background: #FFFFFF; border-radius: 16px; box-shadow: 0 24px 48px rgba(23,21,17,0.12); padding: 28px; z-index: 2; animation: cardFloat 5.5s ease-in-out infinite;">
            <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px;">
              <h3 style="margin: 0; font-size: 22px; font-weight: 600; color: #000000;">Renewal playbook</h3>
              <span style="font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: #66625A; background: #EDE8DA; padding: 6px 10px; border-radius: 999px;">Stage 3 of 5</span>
            </div>
            <div style="display: flex; flex-direction: column; gap: 10px;">
              <div style="display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px;">
                <span style="flex: none; width: 18px; height: 18px; border-radius: 6px; background: #FFB900; display: flex; align-items: center; justify-content: center;"><svg width="10" height="8" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span>
                <span style="font-size: 14px; color: #171511; text-decoration: line-through; opacity: .6;">Usage review sent</span>
              </div>
              <div style="display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px;">
                <span style="flex: none; width: 18px; height: 18px; border-radius: 6px; background: #FFB900; display: flex; align-items: center; justify-content: center;"><svg width="10" height="8" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span>
                <span style="font-size: 14px; color: #171511; text-decoration: line-through; opacity: .6;">Stakeholder map confirmed</span>
              </div>
              <div style="display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 1.5px solid #FFB900; border-radius: 12px; background: rgba(255,185,0,0.08);">
                <span style="flex: none; width: 18px; height: 18px; border-radius: 6px; border: 2px solid #171511;"></span>
                <span style="font-size: 14px; color: #171511; font-weight: 500;">Draft renewal proposal</span>
              </div>
              <div style="display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px; opacity: .5;">
                <span style="flex: none; width: 18px; height: 18px; border-radius: 6px; border: 2px solid #C9C4B4;"></span>
                <span style="font-size: 14px; color: #171511;">Exec sign-off</span>
              </div>
            </div>
          </div>

          <div id="bubbleOriginA" style="position: absolute; right: 36px; top: 0px; width: 1px; height: 1px;"></div>
          <div style="position: absolute; right: 0px; top: 0px; width: 150px; background: #FFFFFF; border-radius: 14px; box-shadow: 0 16px 32px rgba(23,21,17,0.14); padding: 16px 16px 20px; text-align: center; z-index: 3;">
            <div style="position: absolute; top: -14px; left: 50%; transform: translateX(-50%); width: 28px; height: 28px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 10px rgba(23,21,17,0.18);"><svg width="14" height="12" viewBox="0 0 14 12" fill="none"><path d="M1.5 6.2L5 9.7L12.5 1.5" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></div>
            <div style="font-size: 10px; letter-spacing: 0.04em; text-transform: uppercase; color: #66625A; margin: 6px 0 6px;">Owner</div>
            <div style="font-size: 14px; font-weight: 600; color: #000000; margin-bottom: 12px;">Jordan Lee</div>
            <div style="width: 56px; height: 56px; margin: 0 auto; border-radius: 999px; background: #7FB59E; color: #171511; font-size: 18px; font-weight: 700; display: flex; align-items: center; justify-content: center;">JL</div>
          </div>

        </div>
      </div>
    </div>
  </section>

  <!-- ================= One source of truth for every account ================= -->
  <section style="padding: 96px var(--kz-gutter); overflow: hidden; position: relative; z-index: 2;">
    <div style="max-width: 1240px; margin: 0 auto; display: flex; flex-wrap: wrap-reverse; align-items: center; gap: 72px;">

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; justify-content: center;">
        <div id="launchZoneB" style="position: relative; width: 100%; max-width: 540px; height: 340px;">

          <!-- BOLD themed decorative: glow behind the source-of-truth bubble cluster -->
          <div style="position: absolute; left: -40px; top: -30px; width: 280px; height: 220px; background: radial-gradient(circle, #1FA591 0%, transparent 70%); opacity: .2; z-index: 0;"></div>

          <div style="position: absolute; left: -10px; top: -40px; width: 160px; height: 115px; background: #1FA591; opacity: 0.88; border-radius: 26px 26px 26px 6px; box-shadow: 0 20px 36px rgba(31,165,145,.38); animation: bubbleFloat 5.2s ease-in-out infinite; z-index: 0; padding: 18px 20px;">
            <span style="display: block; height: 7px; width: 65%; border-radius: 999px; background: rgba(255,255,255,.88); margin-bottom: 10px;"></span>
            <span style="display: block; height: 7px; width: 42%; border-radius: 999px; background: rgba(255,255,255,.6);"></span>
          </div>
          <div style="position: absolute; left: 200px; top: -10px; width: 64px; height: 48px; background: #FFB900; opacity: 0.92; border-radius: 16px 16px 6px 16px; box-shadow: 0 16px 28px #FFB90066; animation: bubbleFloat 4.3s ease-in-out infinite; animation-delay: .4s; z-index: 0; padding: 8px 10px;">
            <span style="display: block; height: 5px; width: 70%; border-radius: 999px; background: rgba(23,21,17,.45); margin-bottom: 6px;"></span>
            <span style="display: block; height: 5px; width: 45%; border-radius: 999px; background: rgba(23,21,17,.3);"></span>
          </div>

          <div id="bubbleDestA" style="position: absolute; left: 10px; top: 10px; width: 1px; height: 1px;"></div>
          <div style="position: absolute; left: 0px; top: 10px; display: flex; align-items: center; gap: 10px; background: #FFFFFF; border-radius: 999px; padding: 10px 16px; box-shadow: 0 10px 22px rgba(23,21,17,0.1); z-index: 3;">
            <div style="display: flex; height: 10px; width: 64px; border-radius: 999px; overflow: hidden;"><span style="flex: 1; background: #171511;"></span><span style="flex: 1.3; background: #E8432B;"></span><span style="flex: 0.7; background: #EADFB8;"></span></div>
            <span style="font-size: 13px; font-weight: 500; color: #171511; white-space: nowrap;">Risk indicators</span>
          </div>

          <div id="bubbleOriginB" style="position: absolute; left: 20px; top: 90px; width: 1px; height: 1px;"></div>
          <div style="position: absolute; left: 0px; top: 80px; width: 270px; background: #FFFFFF; border-radius: 16px; box-shadow: 0 20px 40px rgba(23,21,17,0.12); padding: 24px; z-index: 2;">
            <div style="display: flex; align-items: flex-end; gap: 14px; height: 140px; margin-bottom: 16px;">
              <div style="width: 28px; height: 85%; background: #E8432B; border-radius: 6px 6px 0 0; transform-origin: bottom; animation: barGrow .9s ease-out both;"></div>
              <div style="width: 28px; height: 55%; background: #FFB900; border-radius: 6px 6px 0 0; transform-origin: bottom; animation: barGrow .9s ease-out both; animation-delay: .1s;"></div>
              <div style="width: 28px; height: 70%; background: #E8432B; border-radius: 6px 6px 0 0; transform-origin: bottom; animation: barGrow .9s ease-out both; animation-delay: .2s;"></div>
              <div style="width: 28px; height: 35%; background: #FFB900; border-radius: 6px 6px 0 0; transform-origin: bottom; animation: barGrow .9s ease-out both; animation-delay: .3s;"></div>
            </div>
            <div style="font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: #66625A; text-align: center;">Risk distribution</div>
          </div>

          <div style="position: absolute; right: 10px; top: 56px; width: 170px; background: #FFFFFF; border-radius: 16px; box-shadow: 0 20px 40px rgba(23,21,17,0.12); padding: 22px; z-index: 2; text-align: center;">
            <div style="width: 110px; height: 110px; margin: 0 auto 14px; border-radius: 999px; background: conic-gradient(#7FB59E 0% 82%, #EDE4C6 82% 100%); display: flex; align-items: center; justify-content: center;"><div style="width: 78px; height: 78px; border-radius: 999px; background: #FFFFFF; display: flex; align-items: center; justify-content: center; font-size: 22px; font-weight: 700; color: #000000;">82%</div></div>
            <div style="font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: #66625A;">Renewal confidence</div>
          </div>

        </div>
      </div>

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; flex-direction: column; gap: 24px;">
        <h2 style="margin: 0; font-size: 40px; line-height: 1.15; font-weight: 500; color: #000000; letter-spacing: -0.01em;">Spot risk before your client says a word</h2>
        <p style="margin: 0; font-size: 17px; line-height: 1.6; color: #4A4639; max-width: 46ch;">Kaizan scores every relationship and flags the warning signs early, so you can step in before a renewal is on the line:</p>
        <div style="display: flex; flex-direction: column; gap: 14px; margin-top: 4px;">
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">A best-in-class health score on every account, tracked over time</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Alerts for quiet stakeholders, dipping sentiment and single-threaded relationships</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Recommended next steps for each at-risk client</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">A clear view of revenue at risk across your whole portfolio</span></div>
        </div>
        <a href="/demo/" style="display: inline-flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 16px; font-weight: 600; color: #171511; border-bottom: 2px solid #FFB900; width: fit-content; padding-bottom: 2px;">Book a demo<svg width="16" height="12" viewBox="0 0 16 12" fill="none"><path d="M1 6H15M15 6L10 1M15 6L10 11" stroke="#171511" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"></path></svg></a>
      </div>

    </div>
  </section>

  <!-- ================= Every action stays inside Kaizan ================= -->
  <section style="padding: 96px var(--kz-gutter); position: relative; z-index: 2;">
    <div style="max-width: 1240px; margin: 0 auto; display: flex; flex-wrap: wrap; align-items: center; gap: 72px;">

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; flex-direction: column; gap: 24px;">
        <h2 style="margin: 0; font-size: 40px; line-height: 1.15; font-weight: 500; color: #000000; letter-spacing: -0.01em;">Recommendations built on 11M+ client conversations</h2>
        <p style="margin: 0; font-size: 17px; line-height: 1.6; color: #4A4639; max-width: 46ch;">Kaizan learns from 11M+ client conversations, so every suggestion is grounded in what actually works:</p>
        <div style="display: flex; flex-direction: column; gap: 14px; margin-top: 4px;">
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Forecast-based recommendations for every account</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Every client benchmarked against best-in-class teams</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Insight from every meeting, email and chat in one place</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">No spreadsheets, no guesswork, no relying on memory</span></div>
        </div>
        <a href="/demo/" style="display: inline-flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 16px; font-weight: 600; color: #171511; border-bottom: 2px solid #FFB900; width: fit-content; padding-bottom: 2px;">Book a demo<svg width="16" height="12" viewBox="0 0 16 12" fill="none"><path d="M1 6H15M15 6L10 1M15 6L10 11" stroke="#171511" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"></path></svg></a>
      </div>

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; justify-content: center;">
        <div id="launchZone" style="position: relative; width: 100%; max-width: 600px; height: 540px;">

          <!-- BOLD themed decorative: oversized chat bubbles -->
          <div style="position: absolute; right: -30px; top: -20px; width: 320px; height: 260px; background: radial-gradient(circle, #2F5FE0 0%, transparent 70%); opacity: .22; z-index: 0;"></div>

          <div id="bubbleOrigin" style="position: absolute; right: 150px; top: 40px; width: 1px; height: 1px;"></div>
          <div id="bubbleDestB" style="position: absolute; right: 190px; top: 70px; width: 1px; height: 1px;"></div>

          <div style="position: absolute; right: 120px; top: -10px; width: 190px; height: 118px; background: #2F5FE0; border-radius: 30px 30px 30px 8px; box-shadow: 0 26px 44px rgba(47,95,224,.35); animation: bigBob 4.2s ease-in-out infinite; --r: -6deg; z-index: 1; padding: 22px 26px;">
            <span style="display: block; height: 11px; border-radius: 6px; background: rgba(255,255,255,.92); width: 100%;"></span>
            <span style="display: block; height: 11px; border-radius: 6px; background: rgba(255,255,255,.72); width: 76%; margin-top: 10px;"></span>
            <span style="display: block; height: 11px; border-radius: 6px; background: rgba(255,255,255,.55); width: 54%; margin-top: 10px;"></span>
          </div>
          <!-- next to the AI Actions card (right-hand gutter), not stacked on top of it or the assigned-to card -->
          <div style="position: absolute; right: 14px; top: 240px; width: 110px; height: 128px; background: #E8432B; border-radius: 26px 26px 8px 26px; box-shadow: 0 22px 38px rgba(232,67,43,.32); animation: bigBob 4.2s ease-in-out infinite; animation-delay: .5s; --r: 7deg; z-index: 2; padding: 18px 16px;">
            <span style="display: block; height: 10px; border-radius: 6px; background: rgba(255,255,255,.92); width: 100%;"></span>
            <span style="display: block; height: 10px; border-radius: 6px; background: rgba(255,255,255,.65); width: 62%; margin-top: 9px;"></span>
          </div>

          <div style="position: absolute; right: 70px; top: 150px; width: 170px; height: 44px; background: radial-gradient(circle, #FFB900 0%, transparent 72%); opacity: .55; animation: glowPulse 2.2s ease-in-out infinite; z-index: 0;"></div>
          <div style="position: absolute; right: 95px; top: 148px; width: 120px; height: 84px; background: #FFB900; border-radius: 30px 30px 30px 8px; box-shadow: 0 22px 38px rgba(23,21,17,.22); display: flex; align-items: center; justify-content: center; gap: 8px; z-index: 2;">
            <span style="width: 12px; height: 12px; border-radius: 999px; background: #171511; animation: typeDot 1.1s infinite; animation-delay: 0s;"></span>
            <span style="width: 12px; height: 12px; border-radius: 999px; background: #171511; animation: typeDot 1.1s infinite; animation-delay: .15s;"></span>
            <span style="width: 12px; height: 12px; border-radius: 999px; background: #171511; animation: typeDot 1.1s infinite; animation-delay: .3s;"></span>
          </div>


          <div style="position: absolute; left: 10px; bottom: 10px; width: 136px; height: 92px; background: #7C5CFC; border-radius: 8px 30px 30px 30px; box-shadow: 0 20px 34px rgba(124,92,252,.3); animation: bigBob 4.2s ease-in-out infinite; animation-delay: .9s; --r: -4deg; z-index: 0; padding: 16px 20px;">
            <span style="display: block; height: 9px; border-radius: 5px; background: rgba(255,255,255,.9); width: 100%;"></span>
            <span style="display: block; height: 9px; border-radius: 5px; background: rgba(255,255,255,.6); width: 58%; margin-top: 8px;"></span>
          </div>

          <div style="position: absolute; left: 0; top: 130px; width: 460px; max-width: 100%; background: #FFFFFF; border-radius: 16px; box-shadow: 0 24px 48px rgba(23,21,17,0.12); padding: 28px; z-index: 3;">
            <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px;">
              <h3 style="margin: 0; font-size: 24px; font-weight: 600; color: #000000;">AI Actions</h3>
              <button style="border: none; background: #FFB900; color: #171511; font-size: 14px; font-weight: 600; padding: 10px 16px; border-radius: 999px; display: flex; align-items: center; gap: 6px; cursor: default;"><svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M6 1V11M1 6H11" stroke="#171511" stroke-width="1.8" stroke-linecap="round"></path></svg>New action</button>
            </div>
            <div style="display: flex; flex-direction: column; gap: 12px;">
              <div style="display: flex; align-items: center; gap: 12px; padding: 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px;"><svg width="12" height="16" viewBox="0 0 12 16" fill="none" style="flex: none;"><circle cx="2" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="14" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="14" r="1.4" fill="#C9C4B4"></circle></svg><div style="flex: 1; min-width: 0;"><div style="font-size: 14px; font-weight: 500; color: #171511; margin-bottom: 6px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">Draft renewal proposal - Acme Creative</div><div style="height: 6px; border-radius: 999px; background: #EDE8DA; overflow: hidden;"><div style="width: 70%; height: 100%; background: #FFB900;"></div></div></div><div style="flex: none; width: 28px; height: 28px; border-radius: 999px; background: #D8A678; color: #171511; font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center;">AC</div></div>
              <div style="display: flex; align-items: center; gap: 12px; padding: 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px;"><svg width="12" height="16" viewBox="0 0 12 16" fill="none" style="flex: none;"><circle cx="2" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="14" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="14" r="1.4" fill="#C9C4B4"></circle></svg><div style="flex: 1; min-width: 0;"><div style="font-size: 14px; font-weight: 500; color: #171511; margin-bottom: 6px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">Escalate CARE risk - Northwind</div><div style="height: 6px; border-radius: 999px; background: #EDE8DA; overflow: hidden;"><div style="width: 30%; height: 100%; background: #E8432B;"></div></div></div><div style="flex: none; width: 28px; height: 28px; border-radius: 999px; background: #2F5FE0; color: #FFFBF0; font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center;">N</div></div>
              <div style="display: flex; align-items: center; gap: 12px; padding: 12px; border: 1px solid rgba(23,21,17,0.08); border-radius: 12px;"><svg width="12" height="16" viewBox="0 0 12 16" fill="none" style="flex: none;"><circle cx="2" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="2" cy="14" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="2" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="8" r="1.4" fill="#C9C4B4"></circle><circle cx="8" cy="14" r="1.4" fill="#C9C4B4"></circle></svg><div style="flex: 1; min-width: 0;"><div style="font-size: 14px; font-weight: 500; color: #171511; margin-bottom: 6px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">Prep QBR deck - Stark Industries</div><div style="height: 6px; border-radius: 999px; background: #EDE8DA; overflow: hidden;"><div style="width: 45%; height: 100%; background: #FFB900;"></div></div></div><div style="flex: none; width: 28px; height: 28px; border-radius: 999px; background: #7FB59E; color: #171511; font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center;">SI</div></div>
            </div>
          </div>

          <div style="position: absolute; right: 12px; top: 60px; width: 148px; background: #FFFFFF; border-radius: 14px; box-shadow: 0 16px 32px rgba(23,21,17,0.14); padding: 16px 16px 20px; text-align: center; z-index: 4;">
            <div style="position: absolute; top: -14px; left: 50%; transform: translateX(-50%); width: 28px; height: 28px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 10px rgba(23,21,17,0.18);"><svg width="14" height="12" viewBox="0 0 14 12" fill="none"><path d="M1.5 6.2L5 9.7L12.5 1.5" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></div>
            <div style="font-size: 10px; letter-spacing: 0.04em; text-transform: uppercase; color: #66625A; margin: 6px 0 6px;">Assigned to</div>
            <div style="font-size: 14px; font-weight: 600; color: #000000; margin-bottom: 12px;">Priya Shah</div>
            <div style="width: 56px; height: 56px; margin: 0 auto; border-radius: 999px; background: #FFB900; color: #171511; font-size: 18px; font-weight: 700; display: flex; align-items: center; justify-content: center;">PS</div>
          </div>

        </div>
      </div>
    </div>
  </section>

  <!-- ================= One view of every client relationship ================= -->
  <section style="padding: 96px var(--kz-gutter); position: relative; z-index: 2;">
    <div style="max-width: 1240px; margin: 0 auto; display: flex; flex-wrap: wrap-reverse; align-items: center; gap: 72px;">

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; justify-content: center;">
        <div id="revealZone" style="position: relative; width: 100%; max-width: 600px; height: 604px;">

          <div id="bubbleDest" style="position: absolute; left: 110px; top: 60px; width: 1px; height: 1px;"></div>

          <!-- BOLD themed decorative: arrival burst, confetti bubbles -->
          <div style="position: absolute; left: -30px; top: -10px; width: 300px; height: 240px; background: radial-gradient(circle, #E8432B 0%, transparent 70%); opacity: .18; z-index: 0;"></div>

          <div style="position: absolute; left: 10px; top: 0px; width: 210px; height: 128px; background: #2F5FE0; border-radius: 30px 30px 30px 8px; box-shadow: 0 26px 44px rgba(47,95,224,.35); z-index: 2; display: flex; align-items: center; justify-content: center;">
            <svg width="54" height="40" viewBox="0 0 54 40" fill="none"><path d="M2 20L14 31L26 10" stroke="#FFFFFF" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"></path><path d="M22 20L34 31L52 4" stroke="#FFFFFF" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"></path></svg>
          </div>

          <span style="animation: confetti1 1.8s ease-out infinite; animation-delay: .3s; position: absolute; left: 230px; top: 50px; width: 20px; height: 20px; border-radius: 999px; background: #E8432B; z-index: 2;"></span>
          <span style="animation: confetti2 1.8s ease-out infinite; animation-delay: .6s; position: absolute; left: 240px; top: 100px; width: 16px; height: 16px; border-radius: 999px; background: #FFB900; z-index: 2;"></span>
          <span style="animation: confetti3 1.8s ease-out infinite; animation-delay: .9s; position: absolute; left: 150px; top: 110px; width: 14px; height: 14px; border-radius: 999px; background: #2F5FE0; z-index: 2;"></span>

          <div style="position: absolute; left: 330px; top: 60px; width: 92px; height: 58px; background: #1FA591; border-radius: 22px 22px 22px 6px; box-shadow: 0 14px 24px rgba(31,165,145,.3); display: flex; flex-direction: column; justify-content: center; gap: 6px; padding: 0 14px; z-index: 1;">
            <span style="display: block; height: 7px; border-radius: 4px; background: rgba(255,255,255,.9); width: 100%;"></span>
            <span style="display: block; height: 7px; border-radius: 4px; background: rgba(255,255,255,.6); width: 60%;"></span>
          </div>

          <div style="position: absolute; left: 16px; top: 140px; display: flex; align-items: center; gap: 10px; background: #FFFFFF; border-radius: 999px; padding: 10px 16px; box-shadow: 0 10px 22px rgba(23,21,17,0.1); z-index: 3;">
            <svg width="18" height="14" viewBox="0 0 18 14" fill="none"><path d="M1 7L4.5 10.5L9 3" stroke="#2F5FE0" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path><path d="M8 7L11.5 10.5L16 3" stroke="#2F5FE0" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg>
            <span style="font-size: 13px; font-weight: 500; color: #171511; white-space: nowrap;">Signal received</span>
          </div>

          <div style="position: absolute; left: 10px; top: 184px; width: 270px; background: #FFFFFF; border-radius: 16px; box-shadow: 0 20px 40px rgba(23,21,17,0.12); padding: 24px; z-index: 2;">
            <div style="display: flex; align-items: flex-end; gap: 14px; height: 150px; margin-bottom: 16px;">
              <div style="width: 28px; height: 70%; background: #171511; border-radius: 6px 6px 0 0;"></div>
              <div style="width: 28px; height: 100%; background: #FFB900; border-radius: 6px 6px 0 0;"></div>
              <div style="width: 28px; height: 55%; background: #171511; border-radius: 6px 6px 0 0;"></div>
              <div style="width: 28px; height: 40%; background: #FFB900; border-radius: 6px 6px 0 0;"></div>
            </div>
            <div style="font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: #66625A; text-align: center;">CARE score by client</div>
          </div>

          <div style="position: absolute; right: -10px; top: 164px; width: 170px; background: #FFFFFF; border-radius: 16px; box-shadow: 0 20px 40px rgba(23,21,17,0.12); padding: 22px; z-index: 2; text-align: center;">
            <div style="width: 110px; height: 110px; margin: 0 auto 14px; border-radius: 999px; background: conic-gradient(#2F5FE0 0% 64%, #EDE4C6 64% 100%); display: flex; align-items: center; justify-content: center;"><div style="width: 78px; height: 78px; border-radius: 999px; background: #FFFFFF; display: flex; align-items: center; justify-content: center; font-size: 22px; font-weight: 700; color: #000000;">64%</div></div>
            <div style="font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: #66625A;">Expansion rate</div>
          </div>

          <div style="position: absolute; left: 10px; top: 394px; width: 430px; max-width: 100%; background: #FFFFFF; border-radius: 16px; box-shadow: 0 20px 40px rgba(23,21,17,0.12); padding: 26px 26px 20px; z-index: 2;">
            <div style="position: relative; height: 24px; margin-bottom: 10px;">
              <div style="position: absolute; left: 0; right: 0; top: 11px; height: 2px; background: #EADFB8;"></div>
              <div style="position: absolute; left: 50%; top: 2px; width: 2px; height: 20px; background: #171511; opacity: 0.4;"></div>
              <span style="position: absolute; left: 4%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
              <span style="position: absolute; left: 12%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 18%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 30%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
              <span style="position: absolute; left: 36%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 47%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
              <span style="position: absolute; left: 50%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
              <span style="position: absolute; left: 53%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 64%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 70%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
              <span style="position: absolute; left: 80%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #FFB900;"></span>
              <span style="position: absolute; left: 95%; top: 2px; width: 9px; height: 9px; border-radius: 999px; background: #171511;"></span>
            </div>
            <div style="display: flex; justify-content: space-between; font-size: 12px; color: #171511;"><div><div style="font-weight: 600;">0</div><div style="color: #66625A; font-size: 11px;">Minimum</div></div><div style="text-align: center;"><div style="font-weight: 600;">6.8</div><div style="color: #66625A; font-size: 11px;">Peer average</div></div><div style="text-align: right;"><div style="font-weight: 600;">10</div><div style="color: #66625A; font-size: 11px;">Maximum</div></div></div>
          </div>

        </div>
      </div>

      <div style="flex: 1 1 440px; min-width: 320px; display: flex; flex-direction: column; gap: 24px;">
        <h2 style="margin: 0; font-size: 40px; line-height: 1.15; font-weight: 500; color: #000000; letter-spacing: -0.01em;">Turn existing clients into your best growth channel</h2>
        <p style="margin: 0; font-size: 17px; line-height: 1.6; color: #4A4639; max-width: 46ch;">Your clients are already telling you what they want next. Kaizan makes sure you hear it:</p>
        <div style="display: flex; flex-direction: column; gap: 14px; margin-top: 4px;">
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Upsell and cross-sell opportunities flagged the moment they're raised</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Scoped pitches and proposals drafted for you</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Warm re-introductions to dormant contacts</span></div>
          <div style="display: flex; align-items: flex-start; gap: 12px;"><span style="flex: none; width: 22px; height: 22px; border-radius: 999px; background: #FFB900; display: flex; align-items: center; justify-content: center; margin-top: 1px;"><svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" stroke="#171511" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path></svg></span><span style="font-size: 16px; line-height: 1.5; color: #171511;">Expansion tracked against each client's goals</span></div>
        </div>
        <a href="/demo/" style="display: inline-flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 16px; font-weight: 600; color: #171511; border-bottom: 2px solid #FFB900; width: fit-content; padding-bottom: 2px;">Book a demo<svg width="16" height="12" viewBox="0 0 16 12" fill="none"><path d="M1 6H15M15 6L10 1M15 6L10 11" stroke="#171511" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"></path></svg></a>
      </div>
    </div>
  </section>
    </div>'''



def _cs_hero_copy_html(depth: int, home: bool = False) -> str:
    """Hero-v2 headline/lede/CTA for the standalone /client-success-software/
    landing page. Ported from the homepage-redesign branch's
    trial_hero_copy_html() under a new name - kept separate (rather than
    overwriting the shared trial_hero_copy_html(), which render_home() and
    render_confirmation() still use) so the live homepage and its
    /confirmation/ page are completely untouched by this page."""
    p = relpath(depth)
    # The homepage (a replica of this page) carries its own headline/lede;
    # the SEO landing page keeps the original copy.
    if home:
        h1 = 'Protect and grow revenue from the clients you already have'
        lede = ('The client success platform built for client service teams. Our agents know your '
                'clients\' goals, predict account growth, and work with your team to maximize '
                'client ROI, revenue, and margins.')
    else:
        h1 = 'Protect and grow revenue from the clients you already have'
        lede = ('The client success platform built for client service teams. Our agents know your '
                'clients\' goals, predict account growth, and work with your team to maximize '
                'client ROI, revenue, and margins.')
    return f'''<div class="kz-hero-copy kz-hero-copy--v2">
        <div class="kz-hero-deco" aria-hidden="true">
          <div class="kz-hero-bubble kz-hero-bubble--blue"><span></span><span></span></div>
          <div class="kz-hero-bubble kz-hero-bubble--teal"><span></span><span></span></div>
          <div class="kz-hero-bubble kz-hero-bubble--gold"><span></span><span></span></div>
          <span class="kz-hero-dot kz-hero-dot--blue"></span>
          <span class="kz-hero-dot kz-hero-dot--teal"></span>
          <span class="kz-hero-dot kz-hero-dot--gold"></span>
          <span class="kz-hero-dot kz-hero-dot--red"></span>
          <span class="kz-hero-dot kz-hero-dot--purple"></span>
          <span class="kz-hero-dot kz-hero-dot--sage"></span>
        </div>
        <div class="kz-hero-copy-inner{' kz-hero-copy-inner--home' if home else ''}">
          <h1 class="kz-hero-v2-h1">{h1}</h1>
          <p class="kz-hero-v2-lede">{lede}</p>
          <div class="kz-hero-v2-cta">
            <a class="kz-hero-pill" href="{p}demo/">Book a demo</a>
            {watch_video_btn(depth) if home else ''}
          </div>
        </div>
      </div>'''


def _cs_trial_form_html(depth: int) -> str:
    """Ported 14-day-trial form card (no TRIAL_SIGNAL_SVG/badge) for the
    standalone landing page - see _cs_hero_copy_html() for why this is a
    separate function rather than a change to the shared trial_form_html()."""
    p = relpath(depth)
    heard = '\n'.join(f'<option value="{E(o)}">{E(o)}</option>' for o in TRIAL_HEARD_OPTIONS)
    utm = '\n'.join(f'<input type="hidden" name="{tag}" id="mce-{tag}" value="" data-utm="{param}">'
                    for tag, param in TRIAL_UTM_FIELDS)
    arrow = ('<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
             'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
             '<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>')
    return f'''<div class="kz-trial" data-trial>
        <!-- Collapse the optional fields before first paint; trial-form.js is deferred. -->
        <script>document.currentScript.parentNode.classList.add('is-js');</script>
        <form class="kz-trial-form" id="mc-embedded-subscribe-form" name="mc-embedded-subscribe-form"
              action="{E(TRIAL_MC_POST)}" data-mc-json="{E(TRIAL_MC_JSON)}" method="post" target="_blank">
          <h2 class="kz-trial-title">Start your 14-day free trial</h2>
          <p class="kz-trial-sub">Discover the risks and growth opportunities in your own client
            conversations, benchmarked against best-in-class.</p>
          <div class="kz-trial-fields">
            <div class="kz-trial-row">
              <div class="kz-trial-field">
                <label for="mce-FNAME">First name <span class="req" aria-hidden="true">*</span></label>
                <input id="mce-FNAME" name="FNAME" type="text" placeholder="Jamie" autocomplete="given-name" required>
              </div>
              <div class="kz-trial-field">
                <label for="mce-LNAME">Last name <span class="req" aria-hidden="true">*</span></label>
                <input id="mce-LNAME" name="LNAME" type="text" placeholder="Rivera" autocomplete="family-name" required>
              </div>
            </div>
            <div class="kz-trial-row">
              <div class="kz-trial-field">
                <label for="mce-EMAIL">Work email <span class="req" aria-hidden="true">*</span></label>
                <input id="mce-EMAIL" name="EMAIL" type="email" placeholder="you@work.com" autocomplete="email" required>
              </div>
              <div class="kz-trial-field">
                <label for="mce-PHONE">Phone number <span class="req" aria-hidden="true">*</span></label>
                <input id="mce-PHONE" name="PHONE" type="tel" placeholder="07700 900000" autocomplete="tel" required>
              </div>
            </div>
            <div class="kz-trial-more" data-trial-more>
              <div class="kz-trial-more-inner">
                <div class="kz-trial-row">
                  <div class="kz-trial-field">
                    <label for="mce-COMPNAME">Company name <span class="req" aria-hidden="true">*</span></label>
                    <input id="mce-COMPNAME" name="COMPNAME" type="text" placeholder="Acme &amp; Co." autocomplete="organization" required>
                  </div>
                  <div class="kz-trial-field">
                    <label for="mce-JOBT">Job title <span class="req" aria-hidden="true">*</span></label>
                    <input id="mce-JOBT" name="JOBT" type="text" placeholder="Head of Client Services" autocomplete="organization-title" required>
                  </div>
                </div>
                <div class="kz-trial-field">
                  <label for="mce-MMERGE12">How did you hear about us?</label>
                  <select id="mce-MMERGE12" name="MMERGE12">
                    <option value="">Select an option</option>
                    {heard}
                  </select>
                </div>
              </div>
            </div>
          </div>
          <!-- Attribution: filled from the page URL's UTM parameters by trial-form.js -->
          {utm}
          <!-- Tags Mailchimp applies automatically to every signup from this form -->
          <div hidden><input type="hidden" name="tags" value="{TRIAL_MC_TAGS}"></div>
          <!-- Mailchimp bot-prevention field, keep, do not remove -->
          <div style="position:absolute;left:-5000px;" aria-hidden="true">
            <input type="text" name="{TRIAL_MC_HONEYPOT}" tabindex="-1" value="">
          </div>
          <button type="submit" name="subscribe" class="kz-trial-submit">Start my free trial {arrow}</button>
          <p class="kz-trial-msg" data-trial-msg role="status" aria-live="polite"></p>
          <p class="kz-trial-legal" data-trial-legal>
            By submitting your details to Kaizan you are showing interest in our product and so we may
            contact you from time to time about our product and services. You may unsubscribe from these
            communications at any time. Please review our <a href="{p}privacy-policy/">Privacy Policy</a>
            for information on how to unsubscribe and our privacy practices.
          </p>
        </form>
      </div>'''


def _cs_stats_band_html() -> str:
    """Updated stats band (icon + 'avg.' label + white numbers) from the
    design artifact's Section5-Stats - replaces stats_band_html()'s plain
    bold-yellow-number version for this page only."""
    stats = [
        ('<rect x="4" y="3" width="14" height="18" rx="2" stroke="#FFB900" stroke-width="1.8"/>'
         '<path d="M8 8h6M8 12h6M8 16h3" stroke="#FFB900" stroke-width="1.8" stroke-linecap="round"/>'
         '<path d="M17 15l3 3-3 3" stroke="#FFB900" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
         'avg.', '26%+', 'Average revenue increase per client'),
        ('<circle cx="12" cy="12" r="9" stroke="#FFB900" stroke-width="1.8"/>'
         '<path d="M12 7v5l4 2" stroke="#FFB900" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
         'avg.', '5.4 hrs', 'Admin saved per person, every week'),
        ('<circle cx="12" cy="12" r="9" stroke="#FFB900" stroke-width="1.8"/>'
         '<circle cx="12" cy="12" r="5" stroke="#FFB900" stroke-width="1.8"/>'
         '<circle cx="12" cy="12" r="1.4" fill="#FFB900"/>',
         'avg.', '45%', 'Of revenue at risk protected through early signals'),
        ('<path d="M4 15a8 8 0 0116 0" stroke="#FFB900" stroke-width="1.8"/>'
         '<path d="M4 15h16v3a2 2 0 01-2 2H6a2 2 0 01-2-2v-3z" stroke="#FFB900" stroke-width="1.8" stroke-linejoin="round"/>',
         'avg.', '8%', 'Increase in the addressable upsell pool for existing clients'),
        ('<path d="M13 2L3 14h7l-1 8 10-12h-7l1-8z" stroke="#FFB900" stroke-width="1.6" stroke-linejoin="round"/>',
         'avg.', '33%', 'Lower cost to serve each client'),
        ('<path d="M8 21h8M12 17v4M6 4h12v3a6 6 0 01-12 0V4z" stroke="#FFB900" stroke-width="1.8" stroke-linejoin="round"/>'
         '<path d="M6 6H3a3 3 0 003 3M18 6h3a3 3 0 01-3 3" stroke="#FFB900" stroke-width="1.8" stroke-linecap="round"/>',
         None, '11M+', 'Client conversations behind every recommendation'),
    ]

    def _stat(icon, avg_label, num, desc):
        avg_html = (f'<span style="font-size:14px;font-weight:600;color:rgba(255,255,255,.55);">{E(avg_label)}</span>'
                    if avg_label else '')
        return (f'<div><svg width="30" height="30" viewBox="0 0 24 24" fill="none" '
                f'style="margin:0 auto 14px;">{icon}</svg>'
                f'<div style="display:flex;align-items:baseline;justify-content:center;gap:6px;">'
                f'{avg_html}<div style="font-size:46px;font-weight:700;color:#FFFFFF;">{E(num)}</div></div>'
                f'<div style="font-size:17px;color:#ffffff;margin-top:6px;">{E(desc)}</div></div>')

    grid = '\n'.join(_stat(*s) for s in stats)
    return f'''<div class="kz-statsband" style="width: 100%; background: #000000; color: #FFFFFF; position: relative; overflow: hidden;">
  <section style="padding: 96px var(--kz-gutter); position: relative; z-index: 1;">
    <div style="max-width: 1100px; margin: 0 auto; text-align: center;">
      <h2 style="margin: 0 0 56px; font-size: 32px; font-weight: 500; letter-spacing: -0.01em; color: #FFFFFF;">Client teams using Kaizan see significant, measurable results:</h2>
      <div class="kz-statsband-grid" style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 48px 32px;">{grid}</div>
    </div>
  </section>
</div>'''


def _cs_lets_talk_html() -> str:
    """'Let's talk' closer - 3 benefit cards + a Book a demo CTA."""
    cards = [
        ('var(--kz-yellow)', '#171511', 'Protects the revenue you already have'),
        ('#7FB59E', '#171511', 'Gives your team their week back'),
        ('#2F5FE0', '#FFFFFF', 'Unlocks growth inside existing accounts'),
    ]
    cards_html = '\n'.join(
        f'<div class="cs-lt-card" style="background:{bg};color:{fg}">{E(text)}</div>'
        for bg, fg, text in cards
    )
    arrow = ('<svg width="16" height="12" viewBox="0 0 16 12" fill="none" aria-hidden="true">'
             '<path d="M1 6H15M15 6L10 1M15 6L10 11" stroke="currentColor" stroke-width="1.6" '
             'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return f'''<section class="cs-lets-talk">
      <div class="cs-lt-inner">
        <h2 class="cs-lt-title">Let&rsquo;s talk</h2>
        <p class="cs-lt-sub">3 ways Kaizan helps your client-facing team</p>
        <div class="cs-lt-grid">{cards_html}</div>
        <a class="kz-btn kz-btn-black cs-lt-cta" href="/demo/">Book a demo {arrow}</a>
      </div>
    </section>'''


# --- 'Explore everything Kaizan does' visuals: colourful panels with ink outlines ---
_MV_INK = '#1C1917'
_MV_CHECK = ('<svg width="12" height="10" viewBox="0 0 12 10" fill="none"><path d="M1 5L4.2 8.2L11 1" '
             'stroke="#1C1917" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>')
_MV_ALERT = ('<svg width="12" height="12" viewBox="0 0 24 24" fill="none"><path d="M12 3L2 20h20L12 3z" '
             'stroke="#1C1917" stroke-width="2.4" stroke-linejoin="round"/><path d="M12 9v5" stroke="#1C1917" '
             'stroke-width="2.4" stroke-linecap="round"/></svg>')
_MV_BULB = ('<svg width="13" height="13" viewBox="0 0 24 24" fill="none"><path d="M9 18h6M10 21h4M12 3a6 6 0 00-3.5 '
            '10.9c.4.3.5.8.5 1.3V16h6v-.8c0-.5.1-1 .5-1.3A6 6 0 0012 3z" stroke="#1C1917" stroke-width="2" '
            'stroke-linejoin="round"/></svg>')


def _mv_panel(bg, inner, center=False):
    return (f'<div style="height:196px;border-radius:12px;background:{bg};border:1.5px solid {_MV_INK};'
            f'box-sizing:border-box;padding:20px;display:flex;flex-direction:column;justify-content:center;'
            f'gap:10px;{"align-items:center;" if center else ""}">{inner}</div>')


def _mv_row(icon_bg, icon_svg, text, muted=False, dashed=False):
    border = '1.5px dashed #6B6560' if dashed else f'1.5px solid {_MV_INK}'
    return (f'<div style="display:flex;align-items:center;gap:10px;background:#FFFFFF;border:1.5px solid {_MV_INK};'
            f'border-radius:10px;padding:8px 12px 8px 8px;box-shadow:3px 3px 0 {_MV_INK}">'
            f'<span aria-hidden="true" style="flex:none;width:26px;height:26px;border-radius:999px;background:{icon_bg};'
            f'border:{border};box-sizing:border-box;display:flex;align-items:center;justify-content:center">{icon_svg}</span>'
            f'<span style="font-size:13px;font-weight:500;color:{"#6B6560" if muted else _MV_INK};line-height:1.3">{text}</span></div>')


def _mv_card(inner, pad='14px 16px', extra=''):
    return (f'<div style="background:#FFFFFF;border:1.5px solid {_MV_INK};border-radius:12px;'
            f'box-shadow:4px 4px 0 {_MV_INK};padding:{pad};{extra}">{inner}</div>')


def _mv_avatar(bg, label, size=48, fs=14, ghost=False, shadow=True):
    if ghost:
        st = (f'background:#E7E5E4;color:#6B6560;border:1.5px dashed #6B6560;')
    else:
        st = (f'background:{bg};color:{_MV_INK};border:1.5px solid {_MV_INK};'
              + (f'box-shadow:3px 3px 0 {_MV_INK};' if shadow else ''))
    return (f'<div style="flex:none;width:{size}px;height:{size}px;border-radius:999px;box-sizing:border-box;{st}'
            f'font-size:{fs}px;font-weight:700;display:flex;align-items:center;justify-content:center">{label}</div>')


def _mv_assistant():
    tile = ('<div style="flex:1;min-width:0;background:#3A2E17;border-radius:10px;display:flex;'
            'align-items:center;justify-content:center">{}</div>')
    kz = ('<div style="flex:1;min-width:0;background:#FFB900;border-radius:10px;border:2px solid #FFFBF0;'
          'box-sizing:border-box;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px">'
          '<img src="/assets/img/kaizan-icon.png" alt="" style="width:36px;height:36px;border-radius:8px;display:block">'
          f'<span style="font-size:11px;font-weight:700;color:{_MV_INK};text-align:center;line-height:1.2">Kaizan<br>joined</span></div>')
    cells = ''.join(tile.format(_mv_avatar(c, l, 40, 13, shadow=False))
                    for c, l in (('#4CC9F0', 'JL'), ('#FF6B6B', 'AC'), ('#06D6A0', 'N')))
    return ('<div style="height:196px;border-radius:12px;background:#1A1917;border:1.5px solid #3A2E17;'
            'box-sizing:border-box;padding:12px;display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:10px">'
            + cells + kz + '</div>')


def _mv_health():
    ring = ('<div style="position:relative;width:96px;height:96px;margin:4px auto 0">'
            '<svg width="96" height="96" viewBox="0 0 96 96" aria-hidden="true" style="position:absolute;inset:0">'
            '<circle cx="48" cy="48" r="38" fill="none" stroke="#D5E2DE" stroke-width="10"/>'
            '<circle cx="48" cy="48" r="38" fill="none" stroke="#427B68" stroke-width="10" stroke-linecap="round" '
            'stroke-dasharray="200.6 238.8" transform="rotate(-90 48 48)"/></svg>'
            '<div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;'
            'justify-content:center;gap:1px"><div style="font-size:24px;font-weight:800;color:#1C1917;'
            'letter-spacing:-0.02em;line-height:1">8.4</div><div style="font-size:8px;font-weight:700;color:#427B68;'
            'background:#DCE7E3;padding:1px 6px;border-radius:999px;line-height:1.3">Thriving</div></div></div>')
    return _mv_panel('#06D6A0', _mv_card('<div style="font-size:13px;font-weight:700;color:#1C1917">Health Score</div>' + ring,
                                         '12px 16px', 'width:100%;box-sizing:border-box;'), center=True)


def _mv_expansion():
    bars = ''.join(
        f'<div style="flex:1;height:{h}%;background:{c};border:1.5px solid {_MV_INK};border-bottom:none;'
        f'box-sizing:border-box;border-radius:6px 6px 0 0"></div>'
        for h, c in ((35, '#E7E5E4'), (50, '#E7E5E4'), (68, '#FFB900'), (100, '#FFB900')))
    inner = (f'<div style="display:flex;align-items:flex-end;gap:10px;height:74px;border-bottom:1.5px solid {_MV_INK}">{bars}</div>'
             f'<div style="margin-top:12px;display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700;'
             f'color:{_MV_INK};background:#FFFFFF;border:1.5px solid {_MV_INK};border-radius:999px;padding:5px 10px">'
             f'<span style="color:#07795C">&#9650;</span> +$42k opportunity flagged</div>')
    return _mv_panel('#06D6A0', _mv_card(inner))


def _mv_reply():
    lines = ''.join(f'<div style="height:7px;border-radius:999px;background:#E7E5E4;width:{w}%"></div>' for w in (95, 80, 60))
    inner = ('<div style="display:flex;align-items:center;gap:8px;margin-bottom:10px">'
             + _mv_avatar('#4CC9F0', 'JL', 26, 8, shadow=False)
             + f'<span style="font-size:13px;font-weight:700;color:{_MV_INK}">Reply to Jordan Lee</span></div>'
             f'<div style="display:flex;flex-direction:column;gap:7px">{lines}</div>'
             '<div style="margin-top:12px;font-size:12px;font-weight:700;color:#1E7CA0">&#10003; Draft ready for review</div>')
    return _mv_panel('#FFB900', _mv_card(inner))


def _mv_qbr():
    side = (f'<div style="width:70px;height:98px;background:#FFFBF0;border:1.5px solid {_MV_INK};box-sizing:border-box;'
            f'border-radius:8px;transform:rotate({{}}deg);box-shadow:4px 4px 0 {_MV_INK}"></div>')
    mid = (f'<div style="margin:0 -14px;position:relative;z-index:1"><div style="width:78px;height:108px;background:#B388FF;'
           f'border:1.5px solid {_MV_INK};box-sizing:border-box;border-radius:8px;box-shadow:4px 4px 0 {_MV_INK};'
           f'display:flex;align-items:center;justify-content:center"><svg width="30" height="24" viewBox="0 0 26 20" '
           f'fill="none" aria-hidden="true"><rect x="1" y="12" width="4" height="7" fill="#1C1917"/><rect x="7" y="7" '
           f'width="4" height="12" fill="#1C1917"/><rect x="13" y="10" width="4" height="9" fill="#1C1917"/>'
           f'<rect x="19" y="3" width="4" height="16" fill="#1C1917"/></svg></div></div>')
    return _mv_panel('#FFB900', '<div style="display:flex;align-items:center;justify-content:center">'
                     + side.format(-9) + mid + side.format(9) + '</div>')


def _mv_stakeholders():
    av = ''.join((_mv_avatar('', l, ghost=True) if g else _mv_avatar(c, l))
                 for c, l, g in (('#06D6A0', 'JL', 0), ('', 'PS', 1), ('#FFB900', 'AC', 0), ('', 'NW', 1)))
    inner = (f'<div style="display:flex;flex-direction:column;align-items:center;gap:16px"><div style="display:flex;gap:12px">{av}</div>'
             f'<div style="font-size:12px;font-weight:600;color:{_MV_INK};background:#FFFFFF;border:1.5px solid {_MV_INK};'
             f'border-radius:999px;padding:5px 12px">2 stakeholders gone quiet</div></div>')
    return _mv_panel('#4CC9F0', inner, center=True)


def _mv_ask():
    q = (f'<div style="align-self:flex-end;background:{_MV_INK};color:#FFFBF0;font-size:13px;font-weight:600;padding:9px 14px;'
         f'border-radius:18px 18px 4px 18px;box-shadow:3px 3px 0 #FFFFFF">Is Acme at risk?</div>')
    a = (f'<div style="align-self:flex-start;max-width:92%;background:#FFFFFF;color:{_MV_INK};border:1.5px solid {_MV_INK};'
         f'font-size:13px;line-height:1.4;padding:9px 14px;border-radius:18px 18px 18px 4px;box-shadow:3px 3px 0 {_MV_INK}">'
         f'Yes - sentiment dropped 18% <span style="color:#6B6560;white-space:nowrap">[Oct 3 call]</span></div>')
    return _mv_panel('#FF6B6B', q + a)


def _mv_voice():
    bars = ''.join(
        f'<div style="width:6px;height:{h}%;border-radius:999px;'
        + ('background:#FFB900;outline:1.5px solid #1C1917;' if y else f'background:{_MV_INK};') + '"></div>'
        for h, y in ((40, 0), (70, 0), (100, 1), (55, 0), (85, 1), (35, 0), (65, 0), (90, 1), (45, 0)))
    inner = (f'<div style="display:flex;align-items:center;justify-content:center;gap:6px;height:52px">{bars}</div>'
             f'<div style="margin-top:12px;display:flex;justify-content:center"><span style="font-size:12px;font-weight:700;'
             f'color:{_MV_INK};background:#FFB900;border:1.5px solid {_MV_INK};border-radius:999px;padding:4px 12px">'
             f'96% match to your tone</span></div>')
    return _mv_panel('#B388FF', _mv_card(inner))


def _cs_modules_html() -> str:
    """'Explore everything Kaizan does' module carousel. Reuses the site's
    existing generic carousel engine (initQuoteCarousel in site.js runs
    against any [data-carousel] root), so prev/next/dots/drag/auto-advance
    all work with no extra JS."""
    modules = [
        ('AI Assistant', 'Joins every call and keeps your systems up to date', _mv_assistant()),
        ('AI Helpers', 'Specialist helpers working 24/7 on every client', _mv_panel('#B388FF',
            _mv_row('#06D6A0', _MV_CHECK, 'Reply drafted - Acme Creative')
            + _mv_row('#06D6A0', _MV_CHECK, 'QBR brief compiled - Northwind')
            + _mv_row('#FFB900', _MV_BULB, 'Suggested: re-engage Stark Industries', muted=True))),
        ('Client Health Score', 'Relationship health on every account', _mv_health()),
        ('Client News', 'Every conversation and commitment in one view', _mv_panel('#4CC9F0',
            _mv_row('#FFB900', _MV_CHECK, 'Agenda drafted')
            + _mv_row('#FFB900', _MV_CHECK, 'Metrics compiled')
            + _mv_row('#E7E5E4', '', 'Deck exported', muted=True, dashed=True))),
        ('Risk Watcher', "Early warnings before a client leaves", _mv_panel('#FF6B6B',
            _mv_row('#FF6B6B', _MV_ALERT, 'Acme Creative - sentiment dropping')
            + _mv_row('#FFB900', _MV_ALERT, 'Northwind - renewal in 14 days')
            + _mv_row('#FF6B6B', _MV_ALERT, 'Stark Industries - champion left'))),
        ('Expansion Scout', 'Upsell signals the moment they land', _mv_expansion()),
        ('Reply Drafter', 'Follow-ups written in your voice', _mv_reply()),
        ('QBR Builder', 'Review decks compiled from real conversations', _mv_qbr()),
        ('Stakeholder Map', "See who matters and who's gone quiet", _mv_stakeholders()),
        ('Ask Kaizan', 'Ask anything about any client and get cited answers', _mv_ask()),
        ('My Voice', 'Writes emails in your tone of voice', _mv_voice()),
    ]
    cards_html = '\n'.join(
        f'<div class="cs-modcard">{visual}'
        f'<div class="cs-modcard-title">{E(title)}</div>'
        f'<p class="cs-modcard-desc">{E(desc)}</p></div>'
        for title, desc, visual in modules
    )
    dots_html = '\n'.join(
        f'<button class="kz-carousel-dot" type="button" aria-label="Show module {i + 1}"></button>'
        for i in range(len(modules))
    )
    return f'''<section class="cs-modules">
      <div class="cs-modules-inner">
        <div class="cs-modules-head">
          <h2 class="cs-modules-title">Explore everything Kaizan does</h2>
        </div>
        <div class="kz-carousel" data-carousel>
          <button class="kz-carousel-arrow is-prev" data-carousel-prev type="button" aria-label="Previous module">&lsaquo;</button>
          <div class="kz-carousel-viewport" data-carousel-viewport>{cards_html}</div>
          <button class="kz-carousel-arrow is-next" data-carousel-next type="button" aria-label="Next module">&rsaquo;</button>
        </div>
        <div class="kz-carousel-dots" data-carousel-dots>{dots_html}</div>
      </div>
    </section>'''


def _wp_inner_html() -> str:
    """Copy + two-field form for the Client Service Benchmark 2026 (white paper).
    Shared by the homepage strip and the blog pop-up; submits to the same
    HubSpot form as /resources/white-paper/ via assets/js/wp-strip.js."""
    roles = ['Head of Client Services / CS', 'Client Success Manager', 'Account Director / Manager',
             'Founder / CEO', 'Head of AI / CTO', 'VP / Commercial Leader', 'Marketing / Operations',
             'Agency Leader', 'Other']
    options = '\n'.join(f'<option>{E(r)}</option>' for r in roles)
    _wp_alts = {
        'report-page-01': 'Report page, Finding 01: a bar chart comparing the conversation mix of top and bottom accounts, headed "Top accounts aren\'t afraid to talk about money!"',
        'report-page-08': 'Report page, Finding 08: a bar chart of calls per year by account manager, headed "AMs do two-thirds more comms on Clients that grow."',
        'report-page-care': 'Report page: "The benchmark, in full", a table of sixteen metrics comparing the top and bottom cohorts across the four CARE pillars.',
    }
    pages = ''.join(f'<img src="/assets/img/white-paper/{n}.png" alt="{E(_wp_alts[n])}" width="92" loading="lazy">'
                    for n in ('report-page-01', 'report-page-08', 'report-page-care'))
    return f'''<div class="wp-strip__in">
        <div class="wp-strip__copy">
          <span class="wp-strip__badge"><i></i>The Client Service Benchmark 2026 &middot; Free</span>
          <h2 class="wp-strip__title">What drives higher Revenue &amp; CSAT in the top 10% of account teams</h2>
          <p>The Best vs The Rest: a first-of-its-kind benchmark drawn from 11M+ client conversations, all anonymised. It compares client service professionals where relationships grow with those where they slip away, and shows the 8 behaviours that mark the top 10% of account teams, the KPIs that lead to happy clients and the CARE framework.</p>
          <div class="wp-strip__pages" aria-hidden="true">{pages}</div>
        </div>
        <form class="wp-strip__form" novalidate>
          <h3>Download the Client Service Benchmark 2026</h3>
          <label class="wp-strip__field"><span>Work email</span>
            <input type="email" name="email" placeholder="you@company.com" required autocomplete="email">
            <div class="wp-strip__err" role="alert"></div></label>
          <label class="wp-strip__field"><span>Job title</span>
            <select name="role" required>
              <option value="" disabled selected>Select your role</option>
              {options}
            </select>
            <div class="wp-strip__err" role="alert"></div></label>
          <button type="submit">Get the report &rarr;</button>
          <p class="kz-consent kz-consent--dark">By submitting your details to Kaizan you are showing interest in our product and so we may contact you from time to time about our product and services. You may unsubscribe from these communications at any time. Please review our <a href="https://kaizan.ai/privacy-policy/">Privacy Policy</a> for information on how to unsubscribe and our privacy practices.</p>
          <div class="wp-strip__fail" role="alert">Something went wrong. Please try again.</div>
        </form>
      </div>'''


def _wp_assets(tag: str) -> str:
    css_v = asset_v('assets/css/wp-strip.css')
    js_v = asset_v('assets/js/wp-strip.js')
    return {'css': f'<link rel="stylesheet" href="/assets/css/wp-strip.css{css_v}">',
            'js': f'<script defer src="/assets/js/wp-strip.js{js_v}"></script>'}[tag]


def _wp_strip_html() -> str:
    """Lead strip between the integrations grid and the FAQ."""
    return f'''{_wp_assets('css')}
    <section class="wp-strip" id="report">
      {_wp_inner_html()}
    </section>
    {_wp_assets('js')}'''


def _wp_popup_html() -> str:
    """Blog pop-up (bottom-right card) version of the report form, shown by wp-strip.js after 5s on
    the page (once per visitor until dismissed or submitted)."""
    return f'''{_wp_assets('css')}
    <div class="wp-popup" id="wp-popup" hidden>
      <div class="wp-popup__card wp-strip" role="dialog" aria-modal="false" aria-labelledby="wp-popup-title">
        <button type="button" class="wp-popup__close" aria-label="Close">&times;</button>
        {_wp_inner_html().replace('class="wp-strip__title"', 'class="wp-strip__title" id="wp-popup-title"')}
      </div>
    </div>
    {_wp_assets('js')}'''


def _cs_ai_tools_html() -> str:
    """'Works inside the AI your team already uses' band: ChatGPT / Claude /
    Copilot tabs, each switching a mock chat that answers from Kaizan data.
    Separate from the integrations grid. Tab switching + auto-rotate live in
    home.js; without JS the first panel shows."""
    tools = [
        dict(k='chatgpt', name='ChatGPT',
             q='Which clients need attention this week?',
             a=('Three accounts are trending down. <strong>Northwind</strong> has had no senior '
                'contact in five weeks, and sentiment dipped on the last two calls. '
                '<strong>Harbour &amp; Co.</strong> raised budget concerns twice in email.'),
             src='14 calls · 32 emails · 6 Slack threads'),
        dict(k='claude', name='Claude',
             q='Prep me for tomorrow’s QBR with Harbour &amp; Co.',
             a=('Here’s your brief: wins to lead with, the two open concerns from '
                'September, and who’s new on their side. Suggested agenda attached, '
                'in the style of your last QBR deck.'),
             src='9 calls · 21 emails · 2 decks'),
        dict(k='copilot', name='Copilot',
             q='Draft a follow-up to today’s call with Lumen.',
             a=('Draft ready, in your tone. It recaps the three actions agreed, '
                'confirms the 14 Nov review, and answers their analytics question '
                'with the case study they asked about.'),
             src='Today’s call · 4 emails'),
    ]

    def logo(k):
        src = f'assets/img/ai-tools/{k}.svg'
        return f'<img src="{src}{asset_v(src)}" alt="" width="24" height="24" decoding="async">'

    tabs = '\n'.join(
        f'<button class="kz-ai-tab{" is-active" if i == 0 else ""}" type="button" role="tab" '
        f'aria-selected="{"true" if i == 0 else "false"}" aria-controls="kz-ai-panel-{t["k"]}" '
        f'id="kz-ai-tab-{t["k"]}" data-ai-tab>{logo(t["k"])}<span>{t["name"]}</span></button>'
        for i, t in enumerate(tools)
    )
    k_icon = (f'<img src="assets/img/kaizan-icon.png{asset_v("assets/img/kaizan-icon.png")}" '
              f'alt="" width="16" height="16">')
    panels = '\n'.join(
        f'<div class="kz-ai-panel{" is-active" if i == 0 else ""}" role="tabpanel" '
        f'id="kz-ai-panel-{t["k"]}" aria-labelledby="kz-ai-tab-{t["k"]}" data-ai-panel>'
        f'<div class="kz-ai-chrome">{logo(t["k"])}<span>{t["name"]}</span><i></i><i></i><i></i></div>'
        f'<div class="kz-ai-chat">'
        f'<p class="kz-ai-q">{t["q"]}</p>'
        f'<div class="kz-ai-tool">{k_icon}<span>Searched Kaizan</span><em>{t["src"]}</em></div>'
        f'<p class="kz-ai-a">{t["a"]}</p>'
        f'</div></div>'
        for i, t in enumerate(tools)
    )
    return f'''<section class="kz-ai" id="ai-tools">
      <div class="kz-ai-inner">
        <div class="kz-ai-copy">
          <span class="kz-ai-eyebrow">Works with your AI</span>
          <h2 class="kz-ai-title">Use Kaizan inside ChatGPT, Claude and Copilot</h2>
          <p class="kz-ai-lede">Your team already has an AI tool open all day. Connect Kaizan and it
            can answer about any client from every call, email and Slack thread, with the sources
            to check. No new app to learn.</p>
          <div class="kz-ai-tabs" role="tablist" aria-label="AI tools">{tabs}</div>
          <p class="kz-ai-note">Connects over MCP, so it also works with any other MCP-ready AI tool.</p>
        </div>
        <div class="kz-ai-demo" data-ai-demo>{panels}</div>
      </div>
    </section>'''


def _cs_integrations_faq_html() -> str:
    """'Works with the tools you already use' icon grid + an FAQ accordion.
    The accordion uses native <details>/<summary> - no JS needed."""
    icons_html = '\n'.join(
        f'<div class="cs-int-icon"><div class="cs-int-icon-box">{INT_LOGOS.get(i["k"], "")}</div>'
        f'<div class="cs-int-icon-label">{E(i["name"])}</div></div>'
        for i in INT_DATA
    )
    faqs = [
        ('Is AI built into Kaizan, or is it an add-on?',
         'AI is the core of Kaizan. Your Helpers work from day one, capturing '
         'conversations, drafting follow-ups and flagging risk and opportunity '
         'without any extra setup.'),
        ('How does Kaizan help prevent client churn?',
         "Kaizan scores the health of every relationship and watches for early "
         "warning signs, like a quiet stakeholder or falling sentiment. You get "
         "an alert and a recommended next step while there's still time to act."),
        ('How much time will my team save?',
         'On average, 5.4 hours per person per week. Kaizan handles meeting '
         'notes, follow-ups, system updates and report prep, so your team can '
         'spend that time with clients.'),
        ('How does Kaizan find upsell opportunities?',
         'It listens for buying signals across every meeting, email and chat, '
         'such as a client asking "do you do analytics?". It then flags the '
         'opportunity and drafts a scoped pitch. Teams see an average 8% '
         'increase in their addressable upsell pool.'),
        ('What are the recommendations based on?',
         "Kaizan's forecasts draw on 11M+ client conversations, "
         "benchmarked against best-in-class client teams, plus the "
         "conversations from your own accounts."),
    ]
    plus = ('<svg class="cs-faq-plus" width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden="true">'
            '<path d="M9 2v14M2 9h14" stroke="var(--kz-yellow)" stroke-width="2" stroke-linecap="round"/></svg>')
    faq_html = '\n'.join(
        f'<details class="cs-faq-item">'
        f'<summary class="cs-faq-summary"><span>{E(q)}</span>{plus}</summary>'
        f'<p class="cs-faq-body">{E(a)}</p>'
        f'</details>'
        for q, a in faqs
    )
    return f'''<section class="cs-integrations">
      <div class="cs-int-inner">
        <h2 class="cs-int-title">Works with the tools you already use</h2>
        <div class="cs-int-grid">{icons_html}</div>
      </div>
    </section>
    {_wp_strip_html()}
    <section class="cs-integrations">
      <div class="cs-faq-inner">
        <h2 class="cs-faq-title">Frequently asked questions</h2>
        {faq_html}
      </div>
    </section>'''




def render_customer_success_software(keep_nav: bool = False) -> str:
    """Standalone SEO landing page at /client-success-software/, targeting
    the "customer success software" search term with the same hero-v2 /
    playbooks / stats-band / testimonial design reviewed throughout this
    project's homepage-redesign work (PR #85) - but built independently of
    that still-WIP PR so it can ship on its own.

    Everything the design needs (new hero/why/playbooks/trial-card CSS, the
    two playbooks scroll-sync JS functions, the hero video) is ported in
    here or inlined in this page's own <style>/<script>, rather than
    touching the shared site.css/site.js/render_home().

    keep_nav=True (used for the real homepage, see main()) keeps the full nav
    menu and the home-linked logo instead of trimming to logo + "Book a demo"."""
    p = relpath(0)

    # ---- Quote carousel content (same testimonials as the redesign) ----
    carousel_quotes = [
        dict(q='Kaizan is helping us reduce the manual tasks, the ones that take a '
               'long time but are less valuable, so we can focus on our clients.',
             name='Ada Cavalmoretti', role='Group Account Director', co='Gravity Global',
             blog='client-health/gravity-global-spotting-client-drift'),
        dict(q='This tool is an absolute game-changer. Don’t even question it. '
               'It’s money very well spent. An invaluable customer tool.',
             name='Greg Gifford', role='Chief Operating Officer', co='SearchLab',
             blog='agency-profitability/lean-mean-client-obsessed-agencies'),
        dict(q='We’ve had numerous occasions where we’ve been able to spot and '
               'identify high-risk clients that potentially were going to leave.',
             name='Brandon Smith', role='Managing Director', co='NP Digital',
             blog='client-health/np-digital-ai-client-retention'),
    ]
    _persona_blog = {
        'Derek Grant': 'agency-profitability/tradedoubler-20-percent-efficiency-gain',
        'Fiona Skilton': 'client-health/from-reactive-to-proactive-client-teams',
        'Corin Ward': 'ai-for-client-service/tradedoubler-quantifying-client-conversations',
        'Hannah Carthy': 'qa/cs-leader-qa-hannah-carthy-verkeer',
        'Adam Hopkinson': 'agency-profitability/pashn-protect-revenue-save-time',
        'Gabriella Krite': 'client-software/kite-factory-unify-client-data',
        'Alex Beddoe': 'ai-for-client-service/agency-leaders-act-on-ai-now',
    }
    _by_quote_name = {pp['quote_name']: pp for pp in PERSONAS.values()}
    for _n in ['Derek Grant', 'Fiona Skilton', 'Corin Ward', 'Hannah Carthy',
               'Adam Hopkinson', 'Gabriella Krite', 'Alex Beddoe']:
        _pp = _by_quote_name[_n]
        carousel_quotes.append(dict(q=_pp['quote_pull'], name=_n,
                                    role=_pp['quote_role'], co=_pp['quote_co'],
                                    blog=_persona_blog.get(_n)))
    company_logo = {
        'Gravity Global': 'gravity-global.svg', 'SearchLab': 'searchlab.png',
        'NP Digital': 'np-digital.png', 'Tradedoubler': 'tradedoubler.png',
        'Collective Content': 'collective-content.svg', 'Verkeer': 'verkeer.png',
        'PASHN': 'pashn-media-agency.svg', 'The Kite Factory': 'the-kite-factory.png',
        'Transmission': 'transmission.png',
    }
    logo_h = {
        'Gravity Global': 52, 'SearchLab': 44, 'NP Digital': 52, 'Tradedoubler': 42,
        'Collective Content': 46, 'Verkeer': 52, 'PASHN': 35,
        'The Kite Factory': 84, 'Transmission': 42,
    }

    def _qcard(cq):
        _anon = None   # 'What our clients say' shows real names, photos and logos
        logo = '' if _anon else company_logo.get(cq['co'], '')
        h = logo_h.get(cq['co'], 52)
        inner = (f'<img class="kz-qcard-logo" style="height:{h}px" '
                 f'src="assets/img/clients/{logo}" alt="{E(cq["co"])}">') if logo \
            else f'<span class="kz-qcard-co">{E(cq["co"])}</span>'
        logo_html = '' if _anon else f'<span class="kz-qcard-logobox">{inner}</span>'
        more = (f'<a class="kz-qcard-more" href="blog/{cq["blog"]}/" '
                f'aria-label="Read more: {"customer" if _anon else E(cq["co"])} story">Read more →</a>'
                if cq.get('blog') else '')
        return (f'<figure class="kz-qcard">'
                f'{logo_html}'
                f'<span class="kz-qcard-mark" aria-hidden="true">“</span>'
                f'<q>{E(cq["q"])}</q>'
                f'<figcaption>{portrait(cq["name"], cq["role"], depth=0, named=True)}</figcaption>'
                f'{more}'
                f'</figure>')

    carousel_cards = '\n'.join(_qcard(cq) for cq in carousel_quotes)
    carousel_dots = '\n'.join(
        f'<button class="kz-carousel-dot" type="button" aria-label="Show quote {i + 1}"></button>'
        for i in range(len(carousel_quotes))
    )

    body = f'''
    {nav_html(0)}

    <!-- HERO -->
    <section class="kz-hero kz-hero--trial">
      {_cs_hero_copy_html(0, home=keep_nav)}
      <!-- Phones: the reel sits here, above the trial form (the full-width reel
           section further down is hidden on phones). -->
      <div class="kz-reel kz-hero-reel-m">
        <video class="kz-reel-video" muted loop playsinline preload="none"
               poster="assets/video/hero-intro-poster.jpg{asset_v('assets/video/hero-intro-poster.jpg')}"
               data-play-inview data-play-resume data-start="0.8" aria-label="Kaizan product overview">
          <source src="assets/video/hero-intro.mp4{asset_v('assets/video/hero-intro.mp4')}" type="video/mp4">
        </video>
      </div>
      <div class="kz-trial-col">
        <span class="kz-trial-bubble" aria-hidden="true"><span></span><span></span></span>
        {_cs_trial_form_html(0)}
      </div>
    </section>

    {marquee_html(CLIENT_LOGOS, depth=0)}

    <!-- HERO REEL -->
    <section class="kz-reel-section">
      <div class="kz-reel">
        <video class="kz-reel-video" muted loop playsinline preload="none" width="1920" height="1080"
               poster="assets/video/hero-intro-poster.jpg{asset_v('assets/video/hero-intro-poster.jpg')}"
               data-play-inview data-start="0.8" aria-label="Kaizan product overview">
          <source src="assets/video/hero-intro.mp4{asset_v('assets/video/hero-intro.mp4')}" type="video/mp4">
        </video>
      </div>
    </section>

    <!-- WHY KAIZAN -->
    <section class="kz-why">
      <div class="kz-why-inner">
        <h2 class="kz-why-title">Why choose Kaizan&rsquo;s client intelligence?</h2>
        <div class="kz-why-grid">
          <div class="kz-why-card">
            <div class="kz-why-icon kz-why-icon--gold">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="3" stroke="#171511" stroke-width="2"></circle><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1" stroke="#171511" stroke-width="2" stroke-linecap="round"></path></svg>
            </div>
            <h3 class="kz-why-card-title">Keep the clients you&rsquo;ve won</h3>
            <p class="kz-why-card-desc">Early warning signals flag at-risk accounts while there&rsquo;s still time to act.</p>
          </div>
          <div class="kz-why-card">
            <div class="kz-why-icon kz-why-icon--blue">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="9" stroke="#FFFFFF" stroke-width="2"></circle><path d="M12 7v5l4 2" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"></path></svg>
            </div>
            <h3 class="kz-why-card-title">Get hours back every week</h3>
            <p class="kz-why-card-desc">AI Helpers draft the follow-ups, update your systems and prep the QBRs for you.</p>
          </div>
          <div class="kz-why-card">
            <div class="kz-why-icon kz-why-icon--teal">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="2" y="6" width="20" height="12" rx="2" stroke="#FFFFFF" stroke-width="2"></rect><circle cx="12" cy="12" r="3" stroke="#FFFFFF" stroke-width="2"></circle><path d="M6 9.5v5M18 9.5v5" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round"></path></svg>
            </div>
            <h3 class="kz-why-card-title">Unlock revenue hidden in your accounts</h3>
            <p class="kz-why-card-desc">Upsell and cross-sell signals surface the moment a client mentions them.</p>
          </div>
          <div class="kz-why-card">
            <div class="kz-why-icon kz-why-icon--red">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M9.5 3.5c-1.7 0-3 1.3-3 3 0 .3 0 .6.1.9A3 3 0 005 12.5c0 1.2.7 2.2 1.7 2.7-.1.3-.2.6-.2 1 0 1.7 1.3 3 3 3 .5 0 1-.1 1.4-.4" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path><path d="M14.5 3.5c1.7 0 3 1.3 3 3 0 .3 0 .6-.1.9A3 3 0 0119 12.5c0 1.2-.7 2.2-1.7 2.7.1.3.2.6.2 1 0 1.7-1.3 3-3 3-.5 0-1-.1-1.4-.4" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path><path d="M11 4v15M13 4v15" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round"></path></svg>
            </div>
            <h3 class="kz-why-card-title">11M+ client conversations</h3>
            <p class="kz-why-card-desc">Actions suggested are based on 11M+ client conversations.</p>
          </div>
        </div>
      </div>
    </section>

    <!-- WORKS INSIDE CHATGPT / CLAUDE / COPILOT -->
    {_cs_ai_tools_html()}

    <!-- PLAYBOOKS / RISK / ACTIONS / GROWTH -->
    {playbooks_sections_html()}

    <!-- STATS -->
    {_cs_stats_band_html()}

    <!-- QUOTE CAROUSEL -->
    <section class="kz-quotes">
      <div class="kz-quotes-head">
        <h2 class="kz-quotes-title">What our clients say</h2>
      </div>
      <div class="kz-carousel" data-carousel>
        <button class="kz-carousel-arrow is-prev" type="button" data-carousel-prev aria-label="Previous quote">&lsaquo;</button>
        <div class="kz-carousel-viewport" data-carousel-viewport>
          {carousel_cards}
        </div>
        <button class="kz-carousel-arrow is-next" type="button" data-carousel-next aria-label="Next quote">&rsaquo;</button>
      </div>
      <div class="kz-carousel-dots" data-carousel-dots>{carousel_dots}</div>
      <p class="kz-g2-rating" style="text-align:center;margin:28px 0 0;font-size:15px;">
        <a href="https://www.g2.com/products/kaizan/reviews" target="_blank" rel="noopener" style="color:inherit;text-decoration:underline;">Rated 4.9 out of 5 on G2 (4 reviews)</a>
      </p>
    </section>

    <!-- LET'S TALK -->
    {_cs_lets_talk_html()}

    <!-- MODULES CAROUSEL -->
    {_cs_modules_html()}

    <!-- INTEGRATIONS + FAQ -->
    {_cs_integrations_faq_html()}

    <!-- Anchor only: target of https://kaizan.ai/#james-caples in the blog schema. No visible byline. -->
    <span id="james-caples"></span>

    {footer_html(0)}
    '''

    extra_head = dedent('''\
        <script defer src="assets/js/trial-form.js''' + asset_v('assets/js/trial-form.js') + '''"></script>
        <style>
          /* ============================================================
             Ported homepage-redesign look (hero-v2, Why Kaizan, Playbooks,
             stats band font, restyled trial card, shrunk quote cards).
             Inlined here rather than added to the shared site.css, so the
             live homepage/site.css are completely unaffected by this page.
             ============================================================ */
          .kz-hero--trial {
            grid-template-columns: 1fr 1fr;
            column-gap: 44px;
            align-items: stretch;
            padding-top: 80px;
            padding-bottom: 12px;
          }
          .kz-hero-copy--v2 { padding: 24px 8px; overflow: visible; display: flex; flex-direction: column; }
          .kz-hero-copy-inner { position: relative; z-index: 2; flex: 1; display: flex; flex-direction: column; justify-content: flex-start; gap: 20px; }
          .kz-hero-v2-h1 {
            margin: 0; font-family: var(--kz-display);
            font-size: clamp(44px, 4.8vw, 66px); line-height: 1.0; font-weight: 800;
            letter-spacing: -0.02em; color: #000; overflow-wrap: break-word;
          }
          /* Homepage title has fixed phrase breaks; cap its size to the column so
             the longest line ("the work that grows") never wraps on its own. */
          .kz-hero-copy-inner--home { container-type: inline-size; }
          /* !important to beat site.css's sitewide h1 size; desktop only so phones keep 34px. */
          @media (min-width: 769px) {
            .kz-hero-copy-inner--home .kz-hero-v2-h1 { font-size: min(clamp(44px, 4.8vw, 66px), 10.4cqi) !important; }
          }
          .kz-hero-v2-lede {
            margin: 0; max-width: 44ch;
            font-size: 20px; line-height: 1.55; font-weight: 500; color: #3F3B2F;
          }
          .kz-hero-v2-cta { align-self: flex-start; margin-top: 0; padding-top: 20px; }
          .kz-hero-pill {
            display: inline-flex; align-items: center; justify-content: center;
            background: var(--kz-yellow); color: var(--kz-ink); font-size: 16px; font-weight: 700;
            padding: 14px 26px; border-radius: 999px; text-decoration: none;
            box-shadow: 0 1px 2px rgba(0,0,0,.08), 0 10px 24px -8px rgba(255,185,0,.55);
            transition: transform .2s ease, box-shadow .2s ease, background .2s ease;
          }
          .kz-hero-pill:hover { transform: translateY(-2px); background: var(--kz-yellow-deep); box-shadow: 0 16px 32px -12px rgba(255,185,0,.6); }
          .kz-hero-deco { position: absolute; inset: 0; z-index: 0; pointer-events: none; transform: translateY(-28px); }
          .kz-hero-bubble {
            position: absolute; border-radius: 26px 26px 26px 6px; padding: 14px 16px;
            animation: heroFloat 5s ease-in-out infinite;
          }
          .kz-hero-bubble span { display: block; height: 7px; border-radius: 999px; }
          .kz-hero-bubble span:first-child { width: 70%; margin-bottom: 9px; background: rgba(255,255,255,.88); }
          .kz-hero-bubble span:last-child { width: 45%; background: rgba(255,255,255,.6); }
          .kz-hero-bubble--blue { left: -22px; top: -46px; width: 120px; height: 70px; background: #1FA591; box-shadow: 0 20px 34px rgba(31,165,145,.38); }
          .kz-hero-bubble--teal { right: 6px; bottom: 4px; width: 100px; height: 70px; background: #2F5FE0; box-shadow: 0 18px 30px rgba(47,95,224,.34); animation-delay: .6s; }
          .kz-hero-bubble--gold { right: 52px; top: -34px; width: 60px; height: 48px; background: #E8432B; box-shadow: 0 14px 24px rgba(232,67,43,.4); animation-delay: .3s; }
          .kz-hero-bubble--gold span:first-child { background: rgba(255,255,255,.88); }
          .kz-hero-bubble--gold span:last-child { background: rgba(255,255,255,.6); }
          .kz-hero-dot { position: absolute; border-radius: 999px; animation: heroFloat 4s ease-in-out infinite; }
          .kz-hero-dot--blue { left: -30px; top: 72px; width: 10px; height: 10px; background: #2F5FE0; }
          .kz-hero-dot--teal { right: -10px; top: 48px; width: 8px; height: 8px; background: #1FA591; animation-delay: .4s; }
          .kz-hero-dot--gold { right: 20px; bottom: 10px; width: 12px; height: 12px; background: var(--kz-yellow); animation-delay: .2s; }
          .kz-hero-dot--red { left: 2px; bottom: -10px; width: 9px; height: 9px; background: #E8432B; animation-delay: .7s; }
          .kz-hero-dot--purple { right: 112px; top: -24px; width: 7px; height: 7px; background: #7C5CFC; animation-delay: .5s; }
          .kz-hero-dot--sage { left: 60px; top: -30px; width: 6px; height: 6px; background: #7FB59E; animation-delay: .9s; }
          @keyframes heroFloat { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-14px); } }
          @media (prefers-reduced-motion: reduce) { .kz-hero-bubble, .kz-hero-dot, .kz-trial-bubble { animation: none; } }
          .kz-trial-col { position: relative; display: flex; flex-direction: column; align-self: center; }
          .kz-trial-col > .kz-trial { flex: 0 0 auto; }
          .kz-trial-bubble {
            position: absolute; top: -44px; right: -12px; z-index: 0;
            width: 150px; height: 96px; padding: 18px 20px;
            background: #7C5CFC; border-radius: 28px 28px 28px 6px;
            box-shadow: 0 20px 34px rgba(124,92,252,.4);
            animation: heroFloat 5s ease-in-out infinite; pointer-events: none;
          }
          .kz-trial-bubble span { display: block; height: 8px; border-radius: 999px; }
          .kz-trial-bubble span:first-child { width: 70%; margin-bottom: 12px; background: rgba(255,255,255,.85); }
          .kz-trial-bubble span:last-child { width: 45%; background: rgba(255,255,255,.6); }
          .kz-reel-section { padding: 20px 24px 12px; }
          .kz-reel { max-width: 100%; margin: 0 auto; background: transparent; text-align: center; }
          /* Fixed 16:9 box from first paint (sized to fit 84vh), so the video doesn't
             start small and jump to full size once its metadata loads. */
          .kz-reel .kz-reel-video { display: block; margin: 0 auto; width: min(100%, calc(84vh * 16 / 9)); height: auto; max-height: none; aspect-ratio: 16 / 9; background: #000; }
          @media (max-width: 768px) { .kz-reel-section { padding: 16px 16px 8px; } .kz-reel-video { max-height: none; } }
          .kz-why { padding: 84px var(--kz-gutter) 72px; }
          .kz-why-inner { max-width: 1280px; margin: 0 auto; }
          .kz-why-title {
            margin: 0 0 56px; text-align: center; font-family: var(--kz-display);
            font-size: clamp(36px, 4.4vw, 54px); font-weight: 800; letter-spacing: -0.02em; line-height: 1.08; color: #000;
          }
          .kz-why-grid { display: grid; grid-template-columns: repeat(4, 1fr); }
          .kz-why-card {
            padding: 6px 36px;
            display: flex; flex-direction: column; align-items: center; gap: 18px; text-align: center;
            border-left: 1px solid var(--kz-line);
          }
          .kz-why-card:first-child { border-left: none; }
          .kz-why-icon {
            width: 72px; height: 72px; border-radius: 20px; flex: none;
            display: flex; align-items: center; justify-content: center;
            animation: iconPop 3.4s ease-in-out infinite;
          }
          .kz-why-icon svg { width: 34px; height: 34px; }
          .kz-why-icon--gold { background: var(--kz-yellow); }
          .kz-why-icon--blue { background: #2F5FE0; animation-delay: .3s; }
          .kz-why-icon--teal { background: #1FA591; animation-delay: .6s; }
          .kz-why-icon--red  { background: #E8432B; animation-delay: .9s; }
          .kz-why-card-title { margin: 0; font-size: 21px; font-weight: 700; line-height: 1.25; color: #000; }
          .kz-why-card-desc { margin: 0; font-size: 16px; line-height: 1.55; color: #4A4639; }
          @keyframes iconPop { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.08); } }
          @media (prefers-reduced-motion: reduce) { .kz-why-icon { animation: none; } }
          .kz-statsband { font-family: var(--kz-sans); }
          @media (max-width: 860px) { .kz-statsband-grid { grid-template-columns: 1fr 1fr !important; } }
          @media (max-width: 560px) {
            /* Phones: stats in an even 2×3 grid with thin dividers, numbers and
               labels sized so every cell reads the same. */
            .kz-statsband > section { padding: 52px var(--kz-gutter) 48px !important; }
            .kz-statsband h2 { font-size: 24px !important; line-height: 1.25; margin-bottom: 28px !important; }
            .kz-statsband .kz-statsband-grid { grid-template-columns: 1fr 1fr !important; gap: 0 !important; }
            .kz-statsband .kz-statsband-grid > div { padding: 20px 10px; }
            .kz-statsband .kz-statsband-grid > div:nth-child(even) { border-left: 1px solid rgba(255,255,255,.16); }
            .kz-statsband .kz-statsband-grid > div:nth-child(n+3) { border-top: 1px solid rgba(255,255,255,.16); }
            .kz-statsband .kz-statsband-grid > div > svg { margin-bottom: 8px !important; }
            .kz-statsband .kz-statsband-grid > div > div:first-of-type > div {
              font-size: 38px !important; line-height: 1 !important; font-variant-numeric: tabular-nums;
            }
            .kz-statsband .kz-statsband-grid > div > div:last-child {
              font-size: 13.5px !important; line-height: 1.4; margin-top: 8px !important; color: rgba(255,255,255,.78) !important;
            }
          }
          .kz-pb { position: relative; overflow: hidden; }
          .kz-pb h2, .kz-pb h3 { font-family: var(--kz-display); }
          .kz-pb h2 { font-weight: 700 !important; letter-spacing: -0.02em; }
          .kz-pb a[href] { border-bottom: 0 !important; padding-bottom: 0 !important; }
          .bubbleTraveler {
            position: absolute; left: 0; top: 0; width: 46px; height: 34px;
            border-radius: 14px 14px 14px 5px; box-shadow: 0 10px 22px rgba(0,0,0,.28);
            opacity: 0; will-change: offset-distance, opacity, transform;
          }
          .travelerLine { position: absolute; left: 7px; right: 9px; height: 3px; border-radius: 2px; background: rgba(255,255,255,.85); }
          @keyframes cardFloat { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-10px); } }
          @keyframes bubbleFloat { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-10px); } }
          @keyframes barGrow { from { transform: scaleY(0); } to { transform: scaleY(1); } }
          @keyframes bigBob { 0%, 100% { transform: translateY(0) rotate(var(--r, 0deg)); } 50% { transform: translateY(-20px) rotate(var(--r, 0deg)); } }
          @keyframes typeDot { 0%, 60%, 100% { transform: translateY(0); opacity: .45; } 30% { transform: translateY(-8px); opacity: 1; } }
          @keyframes glowPulse { 0%, 100% { transform: scale(1); opacity: .55; } 50% { transform: scale(1.35); opacity: .9; } }
          @keyframes confetti1 { from { opacity: 0; transform: translate(0,0) scale(.4); } 50% { opacity: 1; } to { opacity: 0; transform: translate(-70px,-60px) scale(1.1); } }
          @keyframes confetti2 { from { opacity: 0; transform: translate(0,0) scale(.4); } 50% { opacity: 1; } to { opacity: 0; transform: translate(80px,-40px) scale(1.1); } }
          @keyframes confetti3 { from { opacity: 0; transform: translate(0,0) scale(.4); } 50% { opacity: 1; } to { opacity: 0; transform: translate(10px,-90px) scale(1.1); } }
          @media (prefers-reduced-motion: reduce) { .kz-pb [style*="animation"] { animation: none !important; } }
          @media (max-width: 900px) {
            .kz-why-grid { grid-template-columns: 1fr 1fr; row-gap: 48px; }
            .kz-why-card { border-left: none; }
            .kz-why-card:nth-child(even) { border-left: 1px solid var(--kz-line); }
          }
          @media (max-width: 560px) {
            /* Phones: benefits 2×2, compact */
            .kz-why-grid { grid-template-columns: 1fr 1fr; row-gap: 0; }
            .kz-why-card { border-left: none; padding: 22px 10px; gap: 10px; }
            .kz-why-card:nth-child(even) { border-left: 1px solid var(--kz-line); }
            .kz-why-grid .kz-why-card { border-top: none; }
            .kz-why-grid .kz-why-card:nth-child(n+3) { border-top: 1px solid var(--kz-line); }
            .kz-why-icon { width: 48px; height: 48px; }
            .kz-why-card-title { font-size: 16px; }
            .kz-why-card-desc { font-size: 13.5px; }
          }
          @media (max-width: 560px) {
            /* Phones: feature sections (#sceneRoot). The travelling bubbles fly
               across the text in a single column, so they're hidden; spacing,
               headings and illustrations are scaled down to suit the screen. */
            #sceneRoot .bubbleTraveler { display: none !important; }
            #sceneRoot > section { padding: 44px var(--kz-gutter) 52px calc(var(--kz-gutter) + 34px) !important; }
            /* Numbered thread: a line down the left edge links the four sections,
               with a numbered dot in each section's colour at its heading. A small
               bubble rides the line as you scroll (site.js initPbThread). */
            #sceneRoot { counter-reset: pbstep; }
            #sceneRoot > section { counter-increment: pbstep; --pb-c: #2F5FE0; }
            #sceneRoot > section:nth-of-type(2) { --pb-c: #1FA591; }
            #sceneRoot > section:nth-of-type(3) { --pb-c: #E8432B; }
            #sceneRoot > section:nth-of-type(4) { --pb-c: #7C5CFC; }
            #sceneRoot > section::before {
              content: ""; position: absolute; top: 0; bottom: 0; z-index: 0;
              left: calc(var(--kz-gutter) + 10px); width: 2px; background: rgba(23,21,17,.12);
            }
            #sceneRoot > section:first-of-type::before { top: 56px; }
            #sceneRoot > section:last-of-type::before { bottom: 50%; }
            #sceneRoot > section h2 { position: relative; }
            #sceneRoot > section h2::before {
              content: counter(pbstep); position: absolute; left: -35px; top: 3px;
              width: 24px; height: 24px; border-radius: 50%;
              background: var(--pb-c); color: #fff; box-shadow: 0 0 0 4px var(--kz-paper, #FFFBF0);
              font-size: 13px; font-weight: 700; line-height: 24px; text-align: center; letter-spacing: 0;
            }
            #sceneRoot .kz-pb-thread-bubble {
              display: block; position: absolute; z-index: 3; top: 0; pointer-events: none;
              left: calc(var(--kz-gutter) - 4px); width: 30px; height: 22px;
              border-radius: 10px 10px 10px 4px; background: #2F5FE0;
              box-shadow: 0 6px 14px rgba(0,0,0,.22); transition: background .3s ease;
              will-change: transform;
            }
            #sceneRoot .kz-pb-thread-bubble::before, #sceneRoot .kz-pb-thread-bubble::after {
              content: ""; position: absolute; left: 6px; height: 2px; border-radius: 2px; background: rgba(255,255,255,.9);
            }
            #sceneRoot .kz-pb-thread-bubble::before { top: 7px; right: 6px; }
            #sceneRoot .kz-pb-thread-bubble::after { top: 12px; right: 12px; background: rgba(255,255,255,.65); }
            #sceneRoot > section > div { gap: 28px !important; }
            #sceneRoot h2 { font-size: 30px !important; }
            #sceneRoot [style*="flex: 1 1 440px"] { min-width: 0 !important; }
            #sceneRoot [style*="position: relative; width: 100%; max-width"] { zoom: .85; }
            /* Spot-risk illustration: its green bubble sits above the box, over the
               "Book a demo" link once stacked, so give it room. */
            #sceneRoot #launchZoneB { margin-top: 48px; }
            /* Tool icons: 4 per row */
            .cs-int-grid { gap: 14px 6px !important; }
            .cs-int-icon { width: 74px !important; }
          }
          .kz-trial {
            position: relative; overflow: hidden; z-index: 1;
            display: flex; flex-direction: column;
            background: linear-gradient(180deg, #FFCA33 0%, #FFB900 52%, #F0A800 100%);
            color: var(--kz-ink);
            border: 1px solid rgba(0,0,0,.14); border-radius: 16px;
            padding: 30px 32px 28px;
            box-shadow:
              inset 0 2px 0 rgba(255,255,255,.55),
              inset 0 -4px 10px rgba(150,95,0,.22),
              0 2px 4px rgba(40,30,15,.25),
              0 14px 28px -8px rgba(255,185,0,.55),
              0 34px 64px -22px rgba(40,30,15,.5);
          }
          .kz-trial-form { display: flex; flex-direction: column; }
          .kz-trial-form, .kz-trial-done { position: relative; }
          .kz-trial-title { margin: 0; font-size: 27px; font-weight: 700; letter-spacing: -.68px; line-height: 1.2; color: var(--kz-ink); }
          .kz-trial-sub { margin: 10px 0 0; font-size: 16px; font-weight: 500; line-height: 1.55; color: rgba(0,0,0,.72); }
          .kz-trial-fields { margin-top: 22px; display: flex; flex-direction: column; gap: 14px; }
          .kz-trial-row { display: flex; gap: 14px; }
          .kz-trial-row > * { flex: 1; min-width: 0; }
          .kz-trial-field label {
            display: block; margin-bottom: 7px;
            font-family: var(--kz-mono); font-size: 12.5px; font-weight: 700; letter-spacing: .3px;
            text-transform: uppercase; color: rgba(0,0,0,.72);
          }
          .kz-trial-field input, .kz-trial-field select {
            box-sizing: border-box; width: 100%;
            background: rgba(255,255,255,.72); color: var(--kz-ink);
            border: 1px solid rgba(0,0,0,.18); border-radius: 8px;
            font: inherit; font-size: 15.5px; font-weight: 500; padding: 13px 14px;
          }
          .kz-trial-field .req { color: #C0341D; }
          .kz-trial-field input::placeholder { color: rgba(0,0,0,.42); }
          .kz-trial-field input:focus, .kz-trial-field select:focus { outline: 2px solid var(--kz-ink); outline-offset: 1px; }
          .kz-trial-field select {
            appearance: none; -webkit-appearance: none; padding-right: 40px;
            background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1L6 6L11 1' stroke='%23171511' stroke-opacity='0.6' stroke-width='1.4' fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
            background-repeat: no-repeat; background-position: right 14px center;
          }
          .kz-trial-field select option { color: var(--kz-ink); background: #fff; }
          .kz-trial-more { display: grid; grid-template-rows: 1fr; transition: grid-template-rows .35s ease, opacity .35s ease, margin-top .35s ease; }
          .kz-trial.is-js .kz-trial-more:not(.is-open) { grid-template-rows: 0fr; margin-top: -14px; opacity: 0; }
          .kz-trial-more-inner { min-height: 0; overflow: hidden; display: flex; flex-direction: column; gap: 14px; padding: 3px; margin: -3px; }
          .kz-trial-submit {
            margin-top: auto; width: 100%;
            display: flex; align-items: center; justify-content: center; gap: 8px;
            background: var(--kz-ink); color: var(--kz-paper);
            border: none; border-radius: 999px; padding: 16px 22px; cursor: pointer;
            font: inherit; font-size: 16px; font-weight: 600; letter-spacing: -.16px;
            box-shadow: 0 8px 20px -8px rgba(0,0,0,.5);
            transition: transform .2s ease, box-shadow .2s ease;
          }
          /* Always keep breathing room above the button (margin-top:auto only
             spaces it when the form is taller than its fields). */
          .kz-trial-fields { margin-bottom: 26px; }
          .kz-trial-submit:hover { transform: translateY(-1px); box-shadow: 0 14px 28px -10px rgba(0,0,0,.55); }
          .kz-trial-submit:disabled { opacity: .6; cursor: progress; }
          .kz-trial-msg { display: none; margin: 14px 0 0; font-size: 14px; color: #8A1C0C; }
          .kz-trial-msg.is-shown { display: block; }
          .kz-trial-legal { margin: 16px 0 0; font-size: 12px; line-height: 1.55; color: rgba(0,0,0,.6); }
          .kz-trial.is-js .kz-trial-legal:not(.is-open) { display: none; }
          .kz-trial-legal a { color: var(--kz-ink); text-decoration: underline; font-weight: 600; }
          @media (max-width: 1024px) {
            .kz-hero--trial { grid-template-columns: 1fr; row-gap: 36px; }
            .kz-hero--trial .kz-trial { max-width: 640px; }
          }
          .kz-hero-reel-m { display: none; }
          .kz-pb-thread-bubble { display: none; }
          @media (max-width: 768px) {
            .kz-hero-v2-h1 { font-size: 34px; }
            .kz-hero-br { display: none; }
            .kz-hero-v2-lede { font-size: 17px; }
            .kz-trial-bubble { display: none; }
            .kz-trial { padding: 28px 22px 24px; }
            /* Reel moves up into the hero, above the trial form */
            .kz-hero-reel-m { display: block; border-radius: 14px; overflow: hidden; }
            .kz-hero-reel-m .kz-reel-video { display: block; width: 100%; aspect-ratio: 16 / 9; object-fit: cover; background: #000; }
            .kz-reel-section { display: none; }
            /* Floating bubbles framing the heading (room made above it) */
            .kz-hero.kz-hero--trial { padding-top: 18px; }   /* bubbles above the heading supply the top space */
            .kz-hero-copy--v2 { padding-top: 64px; }
            /* Tighten the run from the trial box, past the client logos, to the
               next section (the reel that sat between them moved up). */
            .kz-marquee { margin-top: 4px; padding-top: 12px; padding-bottom: 8px; }
            .kz-why { padding-top: 40px; }
            .kz-hero-copy .kz-hero-deco { display: block; transform: none; }  /* site.css hides it on phones */
            .kz-hero-bubble { padding: 9px 11px; }
            .kz-hero-bubble span { height: 5px; }
            .kz-hero-bubble span:first-child { margin-bottom: 6px; }
            .kz-hero-bubble--blue { left: -6px; top: 4px; width: 74px; height: 44px; }
            .kz-hero-bubble--gold { left: auto; right: 72px; top: 14px; width: 42px; height: 32px; }
            .kz-hero-bubble--teal { right: -4px; bottom: auto; top: -2px; width: 64px; height: 44px; }
            .kz-hero-dot--blue { left: 92px; top: 10px; }
            .kz-hero-dot--purple { right: 128px; top: 44px; }
            .kz-hero-dot--sage { left: 140px; top: 30px; }
            .kz-hero-dot--teal { right: 4px; top: 54px; }
            .kz-hero-dot--gold { right: 8px; bottom: 14px; }
            .kz-hero-dot--red { left: 0; bottom: -4px; }
          }
          @media (max-width: 560px) {
            /* Phones: compact trial box. Fields stay two per row; inputs keep
               16px text so iOS doesn't zoom in when one is tapped. */
            .kz-trial { padding: 20px 16px 18px !important; }
            .kz-trial-title { font-size: 22px; }
            .kz-trial-sub { font-size: 14px; line-height: 1.45; margin-top: 6px; }
            .kz-trial-fields { margin-top: 14px; gap: 10px; margin-bottom: 16px; }
            .kz-trial .kz-trial-row { flex-direction: row; gap: 8px; }   /* site.css stacks them below 460px */
            .kz-trial-field label { font-size: 10.5px; margin-bottom: 4px; }
            .kz-trial-field input, .kz-trial-field select { padding: 9px 10px; font-size: 16px; }
            .kz-trial-submit { padding: 13px 18px; font-size: 15px; }
          }
          .kz-qcard {
            flex: 0 0 300px; max-width: 84vw; margin: 0; scroll-snap-align: start;
            background: #FCF6E2; border: 1px solid var(--kz-line); border-radius: 14px;
            padding: 20px 20px; display: flex; flex-direction: column; align-items: center;
            text-align: center; gap: 8px; position: relative; overflow: hidden;
            box-shadow: 0 2px 6px rgba(40,30,15,.08), 0 14px 26px -10px rgba(40,30,15,.22), 0 32px 50px -20px rgba(40,30,15,.32);
          }
          .kz-qcard::before, .kz-qcard::after { content: ""; position: absolute; left: 0; right: 0; height: 6px; background: var(--kz-yellow); }
          .kz-qcard::before { top: 0; }
          .kz-qcard::after { bottom: 0; }
          .kz-qcard-logobox { height: 42px; display: flex; align-items: center; justify-content: center; }
          .kz-qcard-logo { height: 32px; width: auto; max-width: 160px; object-fit: contain; filter: grayscale(1) brightness(0) opacity(0.85); }
          .kz-qcard-co { font-weight: 700; font-size: 13px; color: var(--kz-ink); }
          .kz-qcard-mark { font-family: Georgia, "Times New Roman", serif; font-weight: 700; font-size: 42px; line-height: 1; color: var(--kz-yellow); margin: -2px 0 -14px; user-select: none; }
          .kz-qcard q {
            font-family: var(--kz-display); font-size: 14.5px; font-weight: 600;
            line-height: 1.4; color: var(--kz-ink); quotes: none; flex: 0 0 auto;
            display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 3; overflow: hidden;
          }
          .kz-qcard q::before, .kz-qcard q::after { content: none; }
          .kz-qcard figcaption { margin: 0; }
          .kz-qcard .kz-portrait { flex-direction: column; gap: 5px; }
          .kz-qcard .kz-portrait .meta { text-align: center; }
          .kz-qcard .kz-portrait .name { font-weight: 700; font-size: 13.5px; color: var(--kz-ink); }
          .kz-qcard .kz-portrait .role { font-size: 12px; color: rgba(0,0,0,.62); }
          .kz-qcard .kz-portrait .avatar { width: 46px; height: 46px; font-size: 15px; box-shadow: 0 0 0 3px var(--kz-yellow); }
          .kz-qcard-more {
            align-self: center;
            font-family: var(--kz-display); font-weight: 700; font-size: 12px;
            color: var(--kz-ink); text-decoration: none; white-space: nowrap;
            padding: 7px 15px; border-radius: 999px;
            border: 1.5px solid var(--kz-yellow); background: var(--kz-yellow);
            transition: filter .18s, box-shadow .18s;
          }
          .kz-qcard-more:hover, .kz-qcard-more:focus-visible { filter: brightness(.94); box-shadow: 0 6px 16px -6px rgba(40,30,15,.5); }

          /* ── Page-only trims (nav, font, testimonial arrows, etc.) ──── */
          __HOMEONLY__
          __NAVHIDE__
          .kz-quotes { position: relative; }
          .kz-quotes .kz-carousel { position: static; }
          .kz-quotes .kz-carousel-arrow {
            display: flex; position: absolute; top: 48px;
            width: 32px; height: 32px; font-size: 15px;
          }
          .kz-quotes .kz-carousel-arrow.is-prev { right: calc(var(--kz-gutter) + 40px); }
          .kz-quotes .kz-carousel-arrow.is-next { right: var(--kz-gutter); }
          @media (max-width: 900px) { .kz-quotes .kz-carousel-arrow { display: none; } }

          .cs-lets-talk { background: var(--kz-sand); padding: 0 var(--kz-gutter); }
          .cs-lt-inner {
            max-width: 1280px; margin: 0 auto; padding: 96px 0;
            text-align: center; display: flex; flex-direction: column; align-items: center; gap: 20px;
          }
          .cs-lt-title { margin: 0; font-size: 44px; line-height: 1.1; font-weight: 700; letter-spacing: -0.02em; }
          .cs-lt-sub { margin: 0; font-size: 22px; font-weight: 700; color: var(--kz-ink); max-width: 46ch; }
          .cs-lt-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 24px; width: 100%; margin-top: 20px; }
          .cs-lt-card {
            min-height: 110px; border-radius: 26px 26px 26px 6px; display: flex;
            align-items: center; justify-content: center; padding: 18px 20px;
            font-size: 15px; font-weight: 600; text-align: center; line-height: 1.4;
            box-shadow: 0 16px 30px rgba(23,21,17,.14);
          }
          .cs-lt-cta { margin-top: 12px; padding: 14px 26px; font-size: 15px; }
          @media (max-width: 760px) { .cs-lt-grid { grid-template-columns: 1fr; } }

          .cs-modules { background: var(--kz-yellow); padding: 0 var(--kz-gutter); }
          .cs-modules-inner { position: relative; max-width: 1240px; margin: 0 auto; padding: 72px 0; }
          .cs-modules-head { margin-bottom: 40px; }
          .cs-modules-title { margin: 0; font-size: 36px; line-height: 1.15; font-weight: 700; letter-spacing: -0.02em; max-width: calc(100% - 160px); }
          .cs-modules .kz-carousel { position: static; }
          .cs-modules .kz-carousel-arrow {
            display: flex; position: absolute; top: 46px;
            width: 44px; height: 44px; font-size: 22px; background: #FFFFFF;
          }
          .cs-modules .kz-carousel-arrow.is-prev { right: 60px; }
          .cs-modules .kz-carousel-arrow.is-next { right: 0; }
          .cs-modcard {
            flex: 0 0 320px; scroll-snap-align: start; background: #000000;
            border-radius: 16px; padding: 28px; display: flex; flex-direction: column; gap: 16px;
          }
          .cs-modcard-title { font-size: 18px; font-weight: 700; color: #FFFFFF; }
          .cs-modcard-desc { margin: 0; font-size: 14px; line-height: 1.6; color: rgba(255,255,255,.78); }
          .cs-modules .kz-carousel-dots { margin-top: 32px; }
          .cs-modules .kz-carousel-dot.is-active { background: #0A0A0A; } /* yellow merges with this band */
          @media (max-width: 760px) { .cs-modules-title { max-width: 100%; } }

          .cs-integrations { background: var(--kz-paper); padding: 0 var(--kz-gutter); }
          .cs-int-inner { max-width: 1280px; margin: 0 auto; padding: 88px 0 72px; text-align: center; }
          .cs-int-title { margin: 0 0 44px; font-size: 34px; line-height: 1.15; font-weight: 700; letter-spacing: -0.02em; }
          .cs-int-grid { display: flex; flex-wrap: wrap; justify-content: center; gap: 20px; }
          .cs-int-icon { display: flex; flex-direction: column; align-items: center; gap: 10px; width: 92px; }
          .cs-int-icon-box {
            background: #FFFFFF; border-radius: 16px; width: 76px; height: 76px;
            display: flex; align-items: center; justify-content: center;
            box-shadow: 0 8px 18px rgba(23,21,17,.07); transition: transform .2s ease;
          }
          .cs-int-icon:hover .cs-int-icon-box { transform: translateY(-3px); }
          .cs-int-icon-box img { width: 30px; height: 30px; object-fit: contain; }
          .cs-int-icon-label { font-size: 12px; font-weight: 600; text-align: center; }
          .cs-faq-inner { max-width: 1280px; margin: 0 auto; padding: 56px 0 110px; }
          .cs-faq-title { margin: 0 0 32px; font-size: 32px; font-weight: 700; letter-spacing: -0.02em; text-align: center; }
          .cs-faq-item { border-bottom: 1px solid var(--kz-line); padding: 22px 4px; }
          .cs-faq-item:last-of-type { border-bottom: none; }
          .cs-faq-summary { display: flex; align-items: center; justify-content: space-between; gap: 16px; font-size: 16px; font-weight: 700; cursor: pointer; list-style: none; }
          .cs-faq-summary::-webkit-details-marker { display: none; }
          .cs-faq-plus { flex: none; transition: transform .25s ease; }
          .cs-faq-item[open] .cs-faq-plus { transform: rotate(45deg); }
          .cs-faq-body { margin: 14px 0 0; font-size: 15px; line-height: 1.6; color: var(--kz-mute); }
          /* ---- Works inside ChatGPT / Claude / Copilot ---- */
          .kz-ai { background: var(--kz-yellow-soft); padding: 88px var(--kz-gutter); }
          .kz-ai-inner { max-width: 1280px; margin: 0 auto; display: grid; grid-template-columns: 1fr 1.05fr; gap: 64px; align-items: center; }
          .kz-ai-eyebrow {
            display: block; width: fit-content; background: #2F5FE0; color: #fff;
            font-size: 17px; font-weight: 700; letter-spacing: -0.015em;
            padding: 11px 19px 12px; border-radius: 18px 18px 18px 6px; margin-bottom: 20px;
            box-shadow: 0 10px 22px -6px rgba(0,0,0,.3); will-change: transform, opacity;
          }
          .kz-ai-title { margin: 0 0 16px; font-size: clamp(32px, 3.6vw, 46px); line-height: 1.08; font-weight: 700; letter-spacing: -0.02em; }
          .kz-ai-lede { margin: 0 0 28px; max-width: 46ch; font-size: 17px; line-height: 1.55; font-weight: 500; color: #3F3B2F; }
          .kz-ai-tabs { display: flex; flex-wrap: wrap; gap: 12px; }
          .kz-ai-tab {
            display: inline-flex; align-items: center; gap: 10px; padding: 12px 18px 12px 14px;
            background: #fff; border: 2px solid var(--kz-ink); border-radius: 14px; cursor: pointer;
            font: inherit; font-size: 16px; font-weight: 700; color: var(--kz-ink);
            box-shadow: 4px 4px 0 var(--kz-ink); transition: transform .15s ease, box-shadow .15s ease, background .15s ease;
          }
          .kz-ai-tab img { width: 24px; height: 24px; }
          .kz-ai-tab:hover { transform: translate(-1px, -1px); box-shadow: 5px 5px 0 var(--kz-ink); }
          .kz-ai-tab.is-active { background: var(--kz-yellow); }
          .kz-ai-tab:focus-visible { outline: 3px solid #2F5FE0; outline-offset: 3px; }
          .kz-ai-note { margin: 22px 0 0; font-size: 14px; color: var(--kz-mute); }
          .kz-ai-demo { display: grid; }
          .kz-ai-panel {
            grid-area: 1 / 1; background: #fff; border: 3px solid var(--kz-ink); border-radius: 20px;
            box-shadow: 8px 8px 0 var(--kz-yellow); overflow: hidden;
            opacity: 0; visibility: hidden; transform: translateY(8px);
            transition: opacity .35s ease, transform .35s ease, visibility 0s linear .35s;
          }
          .kz-ai-panel.is-active { opacity: 1; visibility: visible; transform: none; transition: opacity .35s ease, transform .35s ease; }
          .kz-ai-chrome {
            display: flex; align-items: center; gap: 10px; padding: 14px 20px;
            border-bottom: 2px solid var(--kz-ink); font-size: 15px; font-weight: 700;
          }
          .kz-ai-chrome img { width: 22px; height: 22px; }
          .kz-ai-chrome span { margin-right: auto; }
          .kz-ai-chrome i { width: 9px; height: 9px; border-radius: 50%; background: var(--kz-line-strong); }
          .kz-ai-chat { padding: 26px 24px 28px; display: flex; flex-direction: column; gap: 16px; }
          .kz-ai-q {
            align-self: flex-end; max-width: 80%; margin: 0; padding: 12px 16px;
            background: var(--kz-ink); color: #fff; border-radius: 18px 18px 4px 18px;
            font-size: 15px; line-height: 1.45; font-weight: 600;
          }
          .kz-ai-tool {
            align-self: flex-start; display: inline-flex; align-items: center; flex-wrap: wrap; gap: 6px 8px;
            padding: 7px 12px; background: var(--kz-yellow-soft); border: 1.5px solid var(--kz-yellow);
            border-radius: 999px; font-size: 13px; font-weight: 700;
          }
          .kz-ai-tool img { width: 16px; height: 16px; border-radius: 4px; }
          .kz-ai-tool em { font-style: normal; font-weight: 500; color: var(--kz-mute); }
          .kz-ai-a { margin: 0; font-size: 15.5px; line-height: 1.6; color: var(--kz-ink-2); }
          @media (max-width: 1024px) {
            .kz-ai-inner { grid-template-columns: 1fr; gap: 40px; }
          }
          @media (max-width: 560px) {
            .kz-ai { padding: 56px 20px 60px; }
            .kz-ai-inner { gap: 28px; }
            .kz-ai-eyebrow { margin-bottom: 14px; font-size: 15px; padding: 9px 16px 10px; border-radius: 16px 16px 16px 5px; }
            .kz-ai-title { font-size: 30px; }
            .kz-ai-lede { font-size: 16px; margin-bottom: 22px; }
            .kz-ai-tabs { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
            .kz-ai-tab { flex-direction: column; justify-content: center; gap: 6px; padding: 12px 4px; font-size: 13px; box-shadow: 3px 3px 0 var(--kz-ink); }
            .kz-ai-tab img { width: 26px; height: 26px; }
            .kz-ai-note { font-size: 13px; margin-top: 16px; }
            .kz-ai-panel { box-shadow: 6px 6px 0 var(--kz-yellow); border-radius: 16px; }
            .kz-ai-chat { padding: 20px 16px 22px; gap: 12px; }
            .kz-ai-q { font-size: 14px; max-width: 88%; }
            .kz-ai-a { font-size: 14.5px; }
            .kz-ai-tool { border-radius: 14px; }
          }
          @media (prefers-reduced-motion: reduce) { .kz-ai-panel { transition: none; } }
        </style>
        <!-- Reel play-in-view and the travelling bubbles run from site.js
             (initReel / initPbConnectors); no page-level copy, so they don't run twice. -->''')

    # The homepage (keep_nav) keeps the short brand title; /client-success-software/ is the
    # main commercial page and gets its own keyword-led title and description.
    html = page_head('Client Success Software for Professional Services' if keep_nav else 'Client Success Software for Professional Services', 0,
                     'The client success platform built for client service teams. Our agents know your '
                     'clients\' goals, predict account growth, and work with your team to maximize '
                     'client ROI, revenue, and margins.',
                     extra_head=extra_head) + body + page_foot()
    # page_head(depth=0) writes every asset link (favicons, tokens.css,
    # site.css, site.js) as root-relative ("assets/..."), which is only
    # correct for a page living at the site root. This page is one folder
    # down, so a <base> fixes every one of those links - it has to land
    # before page_head()'s own asset links, which is earlier than extra_head
    # gets injected, hence doing it here rather than via extra_head.
    html = html.replace(
        '<title>Client Success Software for Professional Services · Kaizan</title>' if keep_nav else '<title>Client Success Software for Professional Services · Kaizan</title>',
        '<base href="/">\n        ' + ('<title>Client Success Software for Professional Services · Kaizan</title>' if keep_nav else '<title>Client Success Software for Professional Services · Kaizan</title>'),
        1,
    )
    # Header logo (first occurrence only - not the footer's copy, further
    # down the document) stops linking home on this page.
    if not keep_nav:
        html = re.sub(
            r'<a class="kz-nav-logo" href="/">(.*?)</a>',
            r'<span class="kz-nav-logo">\1</span>',
            html, count=1, flags=re.S,
        )
        # /client-success-software/ duplicates the homepage (same title, description and
        # content), so it stays reachable for campaigns but is kept out of the index; the
        # homepage is the canonical version.
        # noindex also drops it from sitemap.xml and from canonical/hreflang injection.
        html = html.replace('<base href="/">', '<base href="/">\n        <meta name="robots" content="noindex">', 1)
    # Homepage-only overrides: the trial form card is flat Kaizan yellow
    # (no gradient or inner shading) with a tight, close-in soft shadow, and the
    # "Why choose Kaizan" heading runs a size smaller, and the stats-band heading
    # is a touch heavier (inline 400 → 500); the stat cards drop their yellow icons
    # and "avg." labels and show bigger, yellow numbers. The standalone landing page keeps its look.
    # Homepage only: stat numbers count up and the "Let's talk" bubbles pop in
    # when scrolled into view (assets/js/home.js).
    if keep_nav:
        html = html.replace('</body>', f'<script defer src="/assets/js/home.js'
                                        f'{asset_v("assets/js/home.js")}"></script>\n</body>', 1)
    html = html.replace('__HOMEONLY__', (
        ".kz-trial {\n"
        "            background: #FFB900;\n"
        "            box-shadow: 0 1px 2px rgba(40,30,15,.22), 0 4px 8px -2px rgba(40,30,15,.22),\n"
        "                        0 12px 20px -10px rgba(40,30,15,.35);\n"
        "          }\n"
        "          .kz-why-title { font-size: clamp(32px, 3.8vw, 46px); }\n"
        "          .kz-statsband h2 { font-weight: 500 !important; }\n"
        "          .kz-statsband-grid > div > svg,\n"
        "          .kz-statsband-grid > div > div:first-of-type > span { display: none; }\n"
        "          .kz-statsband-grid > div > div:first-of-type > div {\n"
        "            font-size: clamp(52px, 5.6vw, 72px) !important; font-weight: 800 !important;\n"
        "            letter-spacing: -0.03em; line-height: 1;\n"
        "            color: #FFB900 !important; font-variant-numeric: tabular-nums;\n"
        "          }\n"
        "          .cs-lt-grid .cs-lt-card:nth-child(1) { background: #E8432B !important; }\n"
        "          .cs-lt-grid .cs-lt-card:nth-child(2) { background: #1FA591 !important; }\n"
        "          .cs-lt-grid .cs-lt-card {\n"
        "            font-size: 21px; font-weight: 800; letter-spacing: -0.015em; line-height: 1.3;\n"
        "            color: #FFFFFF !important; text-shadow: 0 1px 2px rgba(0,0,0,.28), 0 0 12px rgba(0,0,0,.12);\n"
        "          }\n"
        "          .js-lt-bubbles .cs-lt-grid:not(.is-in) .cs-lt-card { opacity: 0; }\n"
        "          .cs-lt-grid.is-in .cs-lt-card {\n"
        "            animation: ltBubbleIn 1s cubic-bezier(.22,.61,.36,1) both, ltBubbleBob 4s ease-in-out 1s infinite;\n"
        "          }\n"
        "          .cs-lt-grid.is-in .cs-lt-card:nth-child(2) { animation-delay: .4s, 1.4s; }\n"
        "          .cs-lt-grid.is-in .cs-lt-card:nth-child(3) { animation-delay: .8s, 1.8s; }\n"
        "          @keyframes ltBubbleIn { from { opacity: 0; transform: translateX(-48px); } to { opacity: 1; transform: none; } }\n"
        "          @keyframes ltBubbleBob { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-7px); } }\n"
        "          .cs-int-grid .cs-int-icon-box { transition: transform .2s ease, box-shadow .2s ease; }\n"
        "          .cs-int-grid .cs-int-icon:hover .cs-int-icon-box {\n"
        "            box-shadow: 0 0 0 3px #FFB900, 0 10px 20px rgba(23,21,17,.1);\n"
        "          }") if keep_nav else '')
    html = html.replace('__NAVHIDE__', '' if keep_nav else (
        '.kz-nav-links, .kz-nav-toggle { display: none; }\n'
        '          .kz-nav-cta .kz-btn-ghost { display: none; }'), 1)
    return html


# ─────────────────────────────────────────────────────────────────────
# Title Case for every H1 to H3 (site-wide rule). Runs over the final HTML so hand-written
# page headings and Markdown post headings follow the same rule. Only words that are
# entirely lowercase get a capital, so proper nouns, acronyms (CARE, QBR, NDR), brand
# names and mixed-case words (iOS, HubSpot) are left exactly as written. Body text is
# never touched; spelling (UK/US) is never changed.
# ─────────────────────────────────────────────────────────────────────
_TC_SMALL = {'a', 'an', 'the', 'and', 'but', 'or', 'nor', 'for', 'so', 'yet', 'as', 'at', 'by', 'in',
             'of', 'off', 'on', 'per', 'to', 'up', 'via', 'vs', 'with', 'from', 'into', 'than', 'if'}
_TC_HEADING = re.compile(r'(<h([1-3])\b[^>]*>)(.*?)(</h\2>)', re.S)
_TC_WORD = re.compile(r"(?<![&\w#/@.])[A-Za-z][A-Za-z\u2019'\-]*(?![\w;@]|\.[A-Za-z])")
_TC_APOS = ('&rsquo;', '&#39;', '&#x27;', '&apos;', '&lsquo;')


def title_case_heading_text(inner: str) -> str:
    parts = re.split(r'(<[^>]+>|&[#\w]+;)', inner)
    # collect words in order with the text between the previous word and this one
    items, gap = [], ''
    for i, t in enumerate(parts):
        if t.startswith('<'):
            continue
        if t.startswith('&'):
            gap += t
            continue
        pos = 0
        for m in _TC_WORD.finditer(t):
            if m.start() == 0 and i > 0 and parts[i - 1] in _TC_APOS:
                continue  # clitic after an apostrophe entity (Kaizan&rsquo;s)
            items.append((i, m, gap + t[pos:m.start()]))
            gap, pos = '', m.end()
        gap += t[pos:]
    if not items:
        return inner
    last = len(items) - 1
    edits = {}
    for n, (i, m, before) in enumerate(items):
        pieces = re.split(r'(-)', m.group(0))
        after_break = n == 0 or bool(re.search(r'[:?! - \u2013]|&[mn]dash;| - ', before))
        out = []
        for k, piece in enumerate(pieces):
            force = (after_break and k == 0) or (n == last and k == len(pieces) - 1)
            if piece[:1].isupper() and piece[1:].islower() and piece.lower() in _TC_SMALL and not force:
                out.append(piece.lower()); continue  # And -> and, Of -> of mid-heading
            if piece == '-' or not piece or not piece.islower():
                out.append(piece); continue
            out.append(piece if (piece in _TC_SMALL and not force) else piece[0].upper() + piece[1:])
        edits.setdefault(i, []).append((m.start(), m.end(), ''.join(out)))
    for i, es in edits.items():
        t = parts[i]
        for a2, b2, rep in reversed(es):
            t = t[:a2] + rep + t[b2:]
        parts[i] = t
    return ''.join(parts)


def title_case_all_headings():
    skip = {'room', 'dealroom', 'assets', 'node_modules', 'content', 'tools', '.git', '.github', '.claude'}
    n = 0
    for f in ROOT.rglob('*.html'):
        rel = f.relative_to(ROOT)
        top = rel.parts[1] if rel.parts[0] == 'us' and len(rel.parts) > 1 else rel.parts[0]
        if rel.parts[0] in skip or top in ('privacy-policy', 'cookie-policy', 'license-agreement', 'data-processing-agreement'):
            continue
        html = f.read_text(encoding='utf-8')
        new = _TC_HEADING.sub(lambda m: m.group(1) + title_case_heading_text(m.group(3)) + m.group(4), html)
        if new != html:
            f.write_text(new, encoding='utf-8'); n += 1
    print(f'  (Title Case headings applied on {n} page(s))')


LOGO_ALT = {
    'chatgpt': 'ChatGPT logo', 'claude': 'Claude logo', 'copilot': 'Microsoft Copilot logo',
    'microsoft-copilot': 'Microsoft Copilot logo', 'salesforce': 'Salesforce logo', 'monday': 'monday.com logo',
    'hubspot': 'HubSpot logo', 'zoho-crm': 'Zoho CRM logo', 'notion': 'Notion logo', 'looker': 'Looker Studio logo',
    'airtable': 'Airtable logo', 'custify': 'Custify logo', 'zapier': 'Zapier logo', 'make': 'Make logo',
    'clickup': 'ClickUp logo', 'asana': 'Asana logo', 'qualtrics': 'Qualtrics logo', 'survicate': 'Survicate logo',
    'pipedrive': 'Pipedrive logo', 'google-drive': 'Google Drive logo',
}
_IMG_EMPTY_ALT = re.compile(r'<img\b(?![^>]*\baria-hidden)([^>]*?\bsrc="[^"]*?/([\w.-]+?)\.(?:svg|png)[^"]*"[^>]*?)\balt=""')


def label_tool_logos():
    """Third-party tool logos get alt text naming the company ("HubSpot logo"). Images that are
    decorative on purpose (the icon beside the Kaizan wordmark, award coins, avatars beside a name)
    keep an empty alt."""
    skip = {'room', 'dealroom', 'assets', 'node_modules', 'content', 'tools', '.git', '.github', '.claude'}
    n = 0
    for f in ROOT.rglob('*.html'):
        if f.relative_to(ROOT).parts[0] in skip:
            continue
        html = f.read_text(encoding='utf-8')
        new = _IMG_EMPTY_ALT.sub(lambda m: m.group(0)[:-6] + f'alt="{LOGO_ALT[m.group(2)]}"' if m.group(2) in LOGO_ALT else m.group(0), html)
        # The Kaizan icon on its own is the logo; beside the wordmark image it stays decorative.
        new = re.sub(r'(<img\b[^>]*kaizan-icon\.png[^>]*?)\balt=""([^>]*>)(?!\s*<img[^>]*kaizan-logo)',
                     r'\1alt="Kaizan logo"\2', new)
        if new != html:
            f.write_text(new, encoding='utf-8'); n += 1
    print(f'  (tool logo alt text added on {n} page(s))')


def minify_assets():
    """Minify assets/css + assets/js into assets/dist/ (sources stay readable) and point
    every generated page at the minified, content-hashed copy. Runs last, after all
    pages (UK and /us/) are written."""
    import hashlib
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import minify
    dist = ROOT / 'assets' / 'dist'
    names = {}
    for kind, fn in (('css', minify.minify_css), ('js', minify.minify_js)):
        (dist / kind).mkdir(parents=True, exist_ok=True)
        for src in sorted((ROOT / 'assets' / kind).glob(f'*.{kind}')):
            data = fn(src.read_text(encoding='utf-8'))
            (dist / kind / src.name).write_text(data, encoding='utf-8')
            names[(kind, src.name)] = hashlib.md5(data.encode('utf-8')).hexdigest()[:8]
    ref = re.compile(r'((?:\.\./)*/?)assets/(css|js)/([\w.-]+\.(?:css|js))\?v=[0-9a-f]{8}')
    skip = {'.git', '.claude', 'content', 'tools', 'node_modules', 'site-structure-reports'}
    n = 0
    for f in ROOT.rglob('*.html'):
        if skip & set(f.relative_to(ROOT).parts):
            continue
        html = f.read_text(encoding='utf-8')
        new = ref.sub(lambda m: (f'{m.group(1)}assets/dist/{m.group(2)}/{m.group(3)}'
                                 f'?v={names.get((m.group(2), m.group(3)), "")}')
                      if (m.group(2), m.group(3)) in names else m.group(0), html)
        if new != html:
            f.write_text(new, encoding='utf-8')
            n += 1
    print(f'  (assets minified → assets/dist/, {n} page(s) repointed)')


def main():
    print(f'Building Kaizan site → {ROOT}')

    # Top-level pages
    # Homepage is a replica of the /client-success-software/ landing page.
    write(ROOT / 'index.html',                  render_customer_success_software(keep_nav=True))
    write(ROOT / 'product' / 'index.html',      render_product())
    write(ROOT / 'integrations' / 'index.html', render_integrations())
    write(ROOT / 'pricing' / 'index.html',      render_pricing())
    write(ROOT / 'security' / 'index.html',     render_security())
    # Careers page disabled until the content is ready. render_careers() is kept
    # for easy re-enable. The /careers/ directory is removed on build so the page
    # 404s rather than serving stale content.
    _remove_page(ROOT / 'careers')
    write(ROOT / 'faq' / 'index.html',          render_faq())
    # /research/ retired: the white paper at /resources/white-paper/ replaces it (the old URL
    # is a redirect stub, tools/redirects.json).
    _remove_page(ROOT / 'research')
    write(ROOT / 'resources' / 'index.html', render_resources())
    write(ROOT / 'resources' / 'client-health-playbook' / 'index.html', render_client_health_playbook())
    write(ROOT / 'resources' / 'contact-spread-before-cuts' / 'index.html', render_contact_spread())
    write(ROOT / 'resources' / 'contact-spread-before-cuts' / 'thank-you' / 'index.html', render_contact_spread_thanks())
    write(ROOT / 'resources' / 'contact-benchmark' / 'index.html', render_contact_benchmark())
    write(ROOT / 'knowledge-hub' / 'index.html', render_knowledge_hub())
    write(ROOT / 'hall-of-fame' / 'index.html', render_hall_of_fame())
    for w in HALL_OF_FAME:
        write(ROOT / 'hall-of-fame' / w['slug'] / 'index.html', render_hall_of_fame_winner(w))
    # /customers/ renamed to /case-studies/ (old URLs are redirect stubs in tools/redirects.json).
    _remove_page(ROOT / 'customers')
    write(ROOT / 'case-studies' / 'index.html', render_customers())
    # /insights/ retired - the blog now lives at /blog/. render_insights() kept
    # for easy revert; the directory is removed so it doesn't serve stale content.
    _remove_page(ROOT / 'insights')
    write(ROOT / 'about' / 'index.html',        render_about())
    # Calendly interstitial + its confirmation page retired: booking is the popup form.
    _remove_page(ROOT / 'demo')
    _remove_page(ROOT / 'demo-confirmed')
    write(ROOT / 'confirmation' / 'index.html', render_confirmation())
    write(ROOT / '14-day-free-trial' / 'index.html', render_trial_landing())
    write(ROOT / 'book-demo-confirmation' / 'index.html', render_book_demo_confirmation())
    write(ROOT / 'white-paper-confirmation' / 'index.html', render_white_paper_confirmation())
    write(ROOT / 'client-health-playbook-confirmation' / 'index.html', render_client_health_playbook_confirmation())
    write(ROOT / 'client-success-software' / 'index.html',
                                                 render_customer_success_software())
    write(ROOT / '404.html',                    render_404())

    # Marketing / campaign landing pages
    write(ROOT / 'marketing' / 'july-offer' / 'index.html', render_july_offer())
    write(ROOT / 'daruma' / 'index.html', render_daruma())

    # Persona pages
    for slug in PERSONAS:
        write(ROOT / 'for' / slug / 'index.html', render_persona(slug))

    # Case-study detail pages
    for slug in CASE_DATA:
        write(ROOT / 'case-studies' / slug / 'index.html', render_case_study(slug))

    # Blog - Markdown posts from content/blog/<slug>/index.md (see tools/blog.py).
    # Drafts (draft: true) are excluded unless `python3 tools/build.py --drafts`.
    posts = blog.load_posts(include_drafts='--drafts' in sys.argv)
    # /blog/ and its images are fully generated from content/blog, so rebuild them from
    # scratch (a renamed or retired post must not leave a stale page or image behind).
    _remove_page(ROOT / 'blog')
    _remove_page(ROOT / 'assets' / 'img' / 'blog')
    # Copy images before any page is rendered: cover URLs carry a content hash of the copy.
    for post in posts:
        blog.copy_post_images(post['slug'])
    write(ROOT / 'blog' / 'index.html', render_blog_index(posts))
    for topic in blog.TOPICS:
        topic_posts = [p for p in posts if p['topic'] == topic]
        if topic_posts:
            write(ROOT / 'blog' / topic / 'index.html', render_blog_topic(topic, topic_posts))
    for post in posts:
        write(ROOT / 'blog' / post['topic'] / post['slug'] / 'index.html', render_blog_post(post))
    print(f'  ({len(posts)} blog post(s) built)')
    write(ROOT / 'videos' / 'index.html', render_videos(posts))

    # Policies - versioned legal documents from content/policies/ (see README there).
    n_pol = 0
    for pol in POLICIES:
        versions = load_policy_versions(pol['slug'])
        if not versions:
            continue
        write(ROOT / pol['slug'] / 'index.html',
              render_policy(pol, versions[0], versions, dated=False))
        n_pol += 1
        # Only superseded versions get dated archive URLs; the current version
        # lives at the undated URL alone.
        for v in versions[1:]:
            write(ROOT / pol['slug'] / v['date'] / 'index.html',
                  render_policy(pol, v, versions, dated=True))
            n_pol += 1
        # Copy committed per-version PDFs next to the pages.
        import shutil
        for v in versions:
            pdf = _policy_pdf_name(pol['slug'], v['date'])
            if pdf:
                src = ROOT / 'content' / 'policies' / pol['slug'] / f'{v["date"]}.pdf'
                shutil.copy2(src, ROOT / pol['slug'] / pdf)
                print(f'  wrote {pol["slug"]}/{pdf}')
    print(f'  ({n_pol} policy version(s) built)')

    write_redirects()

    build_us_locale()

    # Referral Partner Program landing page. Exact static export of the approved
    # design (self-contained markup + styles, native <details> FAQ, images under
    # assets/img/referral/). Emitted after build_us_locale() because that wipes
    # and rebuilds the /us/ tree. The USD source ships to /us/; a GBP version
    # (figures converted at ~1 GBP = 1.25 USD) ships to the UK root. The count-up
    # reads its currency symbol from the figure text, so it animates in the right
    # currency on each.
    ref_usd = (ROOT / 'content' / 'referral-partners' / 'index.html').read_text(encoding='utf-8')
    ref_gbp = (ref_usd
               .replace('$7,500', '£6,000')
               .replace('$22,050', '£17,640')
               .replace('$22,000', '£17,600')
               .replace('data-target="22050"', 'data-target="17640"')
               # UK "Book a call" CTAs point to the UK partner calendar.
               .replace('https://calendar.app.google/nXCQjV6kHfsmDs5c7',
                        'https://calendar.app.google/eWwFxNXq3mCZqw7HA'))
    # Restyle in the site's visual language without touching the export:
    # load assets/css/partner.css (overrides) + assets/js/partner.js
    # (scroll reveal) into its <head>.
    _partner_head = (
        f'<link rel="stylesheet" href="/assets/css/partner.css{asset_v("assets/css/partner.css")}">'
        f'<script defer src="/assets/js/partner.js{asset_v("assets/js/partner.js")}"></script>\n</head>')
    # Swap the export's sub-brand bar for the shared site nav (needs the site CSS/JS).
    _ref_nav_re = re.compile(r'<nav data-dc-tpl="5".*?</nav>', re.S)
    _ref_site_head = (
        f'<link rel="stylesheet" href="/assets/css/tokens.css{asset_v("assets/css/tokens.css")}">'
        f'<link rel="stylesheet" href="/assets/css/site.css{asset_v("assets/css/site.css")}">'
        f'<script defer src="/assets/js/site.js{asset_v("assets/js/site.js")}"></script>\n')
    def _ref_with_nav(h, us):
        nav = nav_html(2 if us else 1).strip()
        if us:
            nav = nav.replace('href="/"', 'href="/us/"').replace('href="/for/', 'href="/us/for/').replace('href="/demo/', 'href="/us/demo/')
        h = _ref_nav_re.sub(lambda _m: nav, h, count=1)
        # Nav "Book a demo" opens the Book-a-call popup, as on every other page (there is no
        # /demo/ page; build_us_locale() does the same rewrite for the pages it processes).
        h = re.sub(r'href="(?:/us)?/demo/"', 'href="mailto:hello@kaizan.ai" data-book-call', h)
        h = book_call_inject(h, 'us' if us else 'uk')
        return h.replace('<style', _ref_site_head + '<style', 1)
    ref_usd = _ref_with_nav(ref_usd, True)
    ref_gbp = _ref_with_nav(ref_gbp, False)
    ref_usd = ref_usd.replace('</head>', _partner_head, 1)
    ref_gbp = ref_gbp.replace('</head>', _partner_head, 1)
    ref_gbp = _resolve_ld(_inject_default_schema(_inject_seo_head(ref_gbp, '/referral-partners/'),
                                                 '/referral-partners/'), '/referral-partners/', 'uk')
    ref_usd = _resolve_ld(_inject_default_schema(_inject_seo_head(ref_usd, '/referral-partners/'),
                                                 '/referral-partners/'), '/referral-partners/', 'us').replace(
        f'rel="canonical" href="{SITE_ORIGIN}/referral', f'rel="canonical" href="{SITE_ORIGIN}/us/referral').replace(
        f'property="og:url" content="{SITE_ORIGIN}/referral', f'property="og:url" content="{SITE_ORIGIN}/us/referral').replace(
        '<html lang="en">', '<html lang="en-US">', 1)
    for path_rel, html in ((ROOT / 'referral-partners' / 'index.html', ref_gbp),
                           (ROOT / 'us' / 'referral-partners' / 'index.html', ref_usd)):
        path_rel.parent.mkdir(parents=True, exist_ok=True)
        path_rel.write_text(html, encoding='utf-8')
    print('  (referral partner page → /referral-partners/ [GBP] + /us/referral-partners/ [USD])')

    # Private deal rooms (/room/<slug>/): noindex, unlinked, skipped by the sitemap.
    import deal_rooms
    print(f"  (deal rooms: {deal_rooms.build(include_drafts='--drafts' in sys.argv)} built → /room/ and top-level paths)")

    title_case_all_headings()
    label_tool_logos()
    write_sitemap()
    write_llms_txt()
    minify_assets()
    print('Done.')


if __name__ == '__main__':
    main()
