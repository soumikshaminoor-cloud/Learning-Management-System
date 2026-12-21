"""Create starter content: glossary terms and two complete courses (lessons + published quiz).
Idempotent: running it twice does not duplicate anything. It never creates users, attempts or certificates."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from assessments.models import AnswerOption, Question, Quiz
from courses.models import Course, Lesson
from engagement.models import GlossaryTerm

GLOSSARY = [
    ("Phishing", "Attacks", "Fraudulent messages, usually email, designed to trick you into clicking a link, opening a file or giving up credentials."),
    ("Spear phishing", "Attacks", "A phishing attack tailored to a specific person or organisation, using details that make it look genuine."),
    ("Smishing", "Attacks", "Phishing carried out by text message (SMS)."),
    ("Vishing", "Attacks", "Phishing carried out by phone call, often pretending to be a bank, IT support or a government agency."),
    ("Social engineering", "Attacks", "Manipulating people, rather than breaking technology, to get access or information."),
    ("Pretexting", "Attacks", "Inventing a believable story (the pretext) to persuade someone to share information or take an action."),
    ("Business email compromise", "Attacks", "A scam where attackers impersonate an executive or supplier by email to request payments or sensitive data."),
    ("Ransomware", "Malware", "Malware that encrypts your files and demands payment to restore them."),
    ("Malware", "Malware", "Software designed to damage systems or steal data, including viruses, trojans and spyware."),
    ("Spyware", "Malware", "Malware that secretly records activity such as keystrokes or browsing."),
    ("Keylogger", "Malware", "Software or hardware that records what you type, often to steal passwords."),
    ("Multi-factor authentication (MFA)", "Authentication", "Signing in with two or more proofs of identity, such as a password plus a code from an app or a security key."),
    ("Password manager", "Authentication", "A tool that generates and stores unique passwords so you only need to remember one strong master password."),
    ("Passphrase", "Authentication", "A long password made of several unrelated words. Length makes it hard to guess and easy to remember."),
    ("Credential stuffing", "Attacks", "Trying username and password pairs leaked from one breach against other websites, relying on password reuse."),
    ("Zero-day", "Vulnerabilities", "A software flaw that attackers exploit before the vendor has released a fix."),
    ("Patch", "Vulnerabilities", "A software update that fixes security flaws. Installing patches promptly closes known holes."),
    ("VPN", "Network", "A virtual private network encrypts traffic between your device and a VPN server, protecting it on untrusted networks."),
    ("Encryption", "Data protection", "Scrambling data so only someone with the right key can read it."),
    ("Data breach", "Data protection", "An incident in which information is accessed or disclosed without authorisation."),
    ("Personally identifiable information (PII)", "Data protection", "Information that can identify a person, such as a name combined with an ID number, address or date of birth."),
    ("Least privilege", "Data protection", "Giving people only the access they need to do their job, and no more."),
    ("Firewall", "Network", "A control that allows or blocks network traffic according to security rules."),
    ("Insider threat", "Attacks", "Risk posed by someone with legitimate access, whether through malice or accident."),
    ("Shadow IT", "Workplace", "Apps and services used for work without the knowledge or approval of the IT or security team."),
]

COURSES = [
    {
        "title": "Phishing Awareness Essentials", "category": "phishing", "duration": 40,
        "short": "Recognise, resist and report phishing in email, text and phone scams.",
        "description": "Phishing is the most common way attackers get into organisations. This course shows you how phishing works, the red flags to look for and exactly what to do when something looks wrong.",
        "objectives": "Explain how phishing and social engineering work\nSpot the common red flags in suspicious messages\nVerify a request safely before acting on it\nReport suspected phishing quickly",
        "lessons": [
            ("What is phishing?", "How attackers trick people, and why it works.",
             "Phishing is a message that pretends to come from someone you trust so that you will click a link, open an attachment or hand over information.\n\nAttackers rely on emotions rather than technology: urgency (\"your account will be closed today\"), fear, curiosity and the wish to be helpful. Because the weak point is human, even a perfect firewall cannot stop every phish.\n\nVariants include spear phishing (aimed at you personally), smishing (text messages) and vishing (phone calls)."),
            ("Red flags in a message", "Six quick checks before you click.",
             "1. The sender: does the address really match the organisation? Look for small misspellings and unexpected domains.\n\n2. Urgency or threats: pressure to act immediately is the biggest warning sign.\n\n3. Unexpected requests: a surprise invoice, gift-card request or password reset you did not ask for.\n\n4. Links: hover over a link to preview the real destination. If it does not match the text, do not click.\n\n5. Attachments: be careful with unexpected files, especially archives and Office documents asking you to enable macros.\n\n6. Tone and details: generic greetings, odd phrasing and missing context can all give an attacker away."),
            ("Verify, don't trust", "How to check a request safely.",
             "When a message asks for money, credentials or sensitive data, verify it through a second channel you already trust.\n\nCall the person on a number from the company directory, not from the message. Open the website by typing the address yourself or using your own bookmark. For payment changes, follow your finance team's callback procedure every time.\n\nIf a colleague's account sends something strange, assume it may be compromised and tell them by another route."),
            ("Reporting and response", "What to do if you clicked.",
             "Report suspicious messages using your organisation's report button or security mailbox, even if you are not sure. Reports help protect everyone.\n\nIf you clicked a link or opened a file: disconnect from the network if instructed, do not try to clean up on your own, change the affected password from a safe device and contact the security team immediately.\n\nSpeed matters far more than blame. Early reports turn incidents into near misses."),
        ],
        "quiz": {"title": "Phishing Awareness Final Quiz", "pass": 70, "minutes": 10, "attempts": 3,
                 "instructions": "Answer every question. You need 70% to pass.",
                 "questions": [
                     ("mcq", "Which of these is the strongest warning sign of a phishing email?", ["A message that creates pressure to act immediately", "A message sent during working hours", "A message with a company logo", "A message from a colleague you know"], 0),
                     ("tf", "Hovering over a link lets you preview its real destination before clicking.", None, True),
                     ("mcq", "An email from your 'CEO' asks you to buy gift cards urgently and keep it secret. What should you do?", ["Buy them quickly to avoid delay", "Reply asking for more details", "Verify through a trusted channel and report it", "Forward it to your team"], 2),
                     ("tf", "If you clicked a suspicious link, you should wait a few days to see if anything happens.", None, False),
                     ("mcq", "What is smishing?", ["Phishing by phone call", "Phishing by text message", "Phishing by postal mail", "Malware that hides in images"], 1),
                     ("mcq", "Where should you get a phone number to verify a suspicious request?", ["From the suspicious message", "From a trusted directory or official website", "From the sender's signature", "From a reply to the email"], 1),
                 ]},
    },
    {
        "title": "Passwords and Multi-Factor Authentication", "category": "passwords", "duration": 30,
        "short": "Build strong, unique credentials and add a second lock with MFA.",
        "description": "Stolen and reused passwords cause a huge share of breaches. Learn how to create strong passwords, why a password manager is your friend and how multi-factor authentication stops most account takeovers.",
        "objectives": "Create strong, unique passphrases\nUse a password manager\nEnable multi-factor authentication\nRecognise MFA fatigue attacks",
        "lessons": [
            ("Why passwords fail", "Reuse, guessing and leaks.",
             "Attackers rarely guess passwords one by one. They take credentials leaked from one website and try them everywhere, a technique called credential stuffing. If you reuse a password, one breach can open many accounts.\n\nShort, predictable passwords such as names, dates and keyboard patterns are also cracked in seconds."),
            ("Strong passphrases and managers", "Length beats complexity.",
             "Prefer long passphrases of several unrelated words over short strings of symbols. Length is what makes a password hard to crack.\n\nA password manager creates and stores a different strong password for every account, so you only remember one master passphrase. Protect that master passphrase and turn on MFA for the manager itself."),
            ("Multi-factor authentication", "A second lock on every important account.",
             "MFA asks for something you know (password) plus something you have (phone app or security key) or are (fingerprint). Even if a password is stolen, the attacker is stopped at the second step.\n\nPrefer authenticator apps or security keys over SMS codes where possible. Beware of MFA fatigue: if you receive approval prompts you did not request, deny them and report it."),
        ],
        "quiz": {"title": "Passwords and MFA Final Quiz", "pass": 70, "minutes": 0, "attempts": 3,
                 "instructions": "Pass mark is 70%. There is no time limit.",
                 "questions": [
                     ("tf", "Reusing one strong password across all accounts is safe.", None, False),
                     ("mcq", "What makes a password hardest to crack?", ["Replacing letters with symbols", "Length and unpredictability", "Using your birth year", "Changing it every week to a small variation"], 1),
                     ("mcq", "What does a password manager do?", ["Remembers your passwords in a browser tab", "Creates and stores a unique strong password for each account", "Shares passwords with your team", "Removes the need for MFA"], 1),
                     ("tf", "You receive repeated MFA approval prompts you did not trigger. You should approve one to make them stop.", None, False),
                     ("mcq", "Credential stuffing relies on:", ["Breaking encryption", "Reused passwords leaked from other sites", "Physical access to devices", "Guessing PINs"], 1),
                 ]},
    },
]


class Command(BaseCommand):
    help = "Create sample glossary terms and two complete courses with quizzes (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        instructor = User.objects.filter(role=User.Role.ADMIN, is_active=True).order_by("date_joined").first()
        new_terms = 0
        for term, category, definition in GLOSSARY:
            _, created = GlossaryTerm.objects.get_or_create(term=term, defaults={"category": category, "definition": definition})
            new_terms += created
        made = 0
        for spec in COURSES:
            if Course.objects.filter(title=spec["title"]).exists():
                continue
            course = Course.objects.create(
                title=spec["title"], category=spec["category"], duration=spec["duration"], short_description=spec["short"],
                description=spec["description"], learning_objectives=spec["objectives"], instructor=instructor, is_published=True)
            for order, (title, desc, content) in enumerate(spec["lessons"], start=1):
                Lesson.objects.create(course=course, title=title, description=desc, content=content, order=order)
            q = spec["quiz"]
            quiz = Quiz.objects.create(course=course, title=q["title"], description=q["instructions"], passing_percentage=q["pass"],
                                       time_limit=q["minutes"], maximum_attempts=q["attempts"], is_published=True)
            for order, (kind, text, options, correct) in enumerate(q["questions"], start=1):
                question = Question.objects.create(quiz=quiz, question_text=text, question_type=kind, order=order, marks=1)
                if kind == "tf":
                    options, correct = ["True", "False"], 0 if correct else 1
                for i, opt in enumerate(options):
                    AnswerOption.objects.create(question=question, option_text=opt, is_correct=(i == correct), order=i + 1)
            made += 1
        self.stdout.write(self.style.SUCCESS(f"Added {new_terms} glossary term(s) and {made} course(s)."))
