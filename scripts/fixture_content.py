"""The words of the synthetic test documents and the questions about them.

Everything here is invented: no family, person or address is real. The relevance set names, for each
question, the document and page that answer it and a phrase that page holds.
"""

from __future__ import annotations

from dataclasses import dataclass

KNOWN_SENTENCE = "The spare key for the garden shed hangs behind the blue rain barrel."
INVOICE_TOTAL = "1,284.50"


@dataclass(frozen=True)
class Section:
    """One page of the handbook: a heading and its sentences."""

    heading: str
    sentences: tuple[str, ...]


HANDBOOK: tuple[Section, ...] = (
    Section(
        "Heating",
        (
            "The boiler is serviced every October before the first cold week.",
            "The thermostat in the hallway is set to 19 degrees at night.",
            "Bleed the upstairs radiator when it gurgles or stays cold at the top.",
            "The filling loop valve is under the boiler and has a red handle.",
            "Boiler pressure should read between 1.0 and 1.5 bar when cold.",
        ),
    ),
    Section(
        "Water",
        (
            "The main stop tap is below the kitchen sink behind the cutlery drawer.",
            "The water meter is in a box beside the front gate.",
            "Drain the outdoor tap before the first frost to stop the pipe splitting.",
            "The water softener needs a bag of salt every six weeks.",
            "Hard water leaves scale, so descale the kettle once a month.",
        ),
    ),
    Section(
        "Garden",
        (
            KNOWN_SENTENCE,
            "The lawn mower takes unleaded petrol without any oil mixed in.",
            "Prune the apple tree in late January while it is dormant.",
            "The compost bin should be turned every second Sunday in summer.",
            "Frost cloth for the lemon tree is in the blue tub in the loft.",
        ),
    ),
    Section(
        "Roof and gutters",
        (
            "Gutters are cleared in November after the leaves have fallen.",
            "The loft hatch ladder hooks on from the landing with the long pole.",
            "Two spare roof tiles are stacked behind the garage.",
            "The chimney was last swept in the spring and is due again next year.",
            "Moss on the north slope is treated with a zinc strip below the ridge.",
        ),
    ),
    Section(
        "Electrical",
        (
            "The consumer unit is in the cupboard under the stairs.",
            "The circuit marked seven feeds the freezer and must stay on.",
            "Smoke alarms are tested on the first Saturday of each month.",
            "The carbon monoxide alarm sits on the shelf next to the boiler.",
            "A torch and spare fuses are kept in the top hall drawer.",
        ),
    ),
    Section(
        "Appliances",
        (
            "The dishwasher filter is cleaned every two weeks under hot water.",
            "The washing machine drain filter is behind the lower front flap.",
            "The oven fan makes a clicking noise when the grill is left open.",
            "Defrost the chest freezer when the ice is a finger thick.",
            "Warranty cards are filed in the green folder in the study.",
        ),
    ),
)

# The handbook's table of yearly jobs; long enough to run over two pages.
SCHEDULE_HEADER = ("Job", "Month", "Who")
SCHEDULE_JOBS = (
    "Test smoke alarms",
    "Service boiler",
    "Clear gutters",
    "Sweep chimney",
    "Check roof tiles",
    "Descale kettle",
    "Turn mattresses",
    "Wash windows",
    "Oil gate hinges",
    "Prune roses",
)
MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
WHO = ("Adult one", "Adult two", "Contractor")
SCHEDULE_ROWS = 60

INVOICE_LINES = (
    ("Boiler annual service", "1", "145.00"),
    ("Replacement circulation pump", "1", "412.50"),
    ("Radiator valves", "6", "132.00"),
    ("Labour, hours", "7", "595.00"),
)

LETTER = (
    "Dear household,",
    "The annual insurance renewal is enclosed. The premium is 486.00 and it falls due on 14 March.",
    "The policy excess for escape of water is 350.00.",
    "Keep this letter with the house papers.",
    "Example Insurance Company",
)
BUDGET_ROWS = (
    ("Category", "Monthly"),
    ("Groceries", 620),
    ("Electricity", 135),
    ("Water", 48),
    ("Broadband", 39),
    ("School lunches", 85),
)
SLIDES = (
    ("Summer holiday plan", "Two weeks by the coast in August"),
    ("Packing list", "Tent, stove, waterproof jackets, first aid kit"),
    ("Travel", "The ferry leaves at 07:45 from the north quay"),
)
MAIL_SUBJECT = "Your service visit on Tuesday"
MAIL_TEXT = (
    "Hello,\n\nOur engineer will call on Tuesday between 09:00 and 11:00 to service the boiler.\n"
    "The invoice for last month's work is attached.\n\nExample Heating"
)
RECEIPT_LINES = (
    "EXAMPLE HARDWARE",
    "Paint, white 5L      32.99",
    "Masking tape          4.50",
    "Roller set            9.25",
    "TOTAL                46.74",
)
NOTES = """# Allotment notes

## Sowing

Sow broad beans in **February** under the cold frame.

## Watering

Water the tomatoes in the morning, not at night.

```bash
echo "remember the hose timer"
```
"""


@dataclass(frozen=True)
class Question:
    """A question with the document and page that answer it."""

    question: str
    document: str
    page: int
    answer: str


def _handbook(question: str, heading: str, answer: str) -> Question:
    page = next(n for n, section in enumerate(HANDBOOK, 1) if section.heading == heading)
    return Question(question, "report.pdf", page, answer)


RELEVANCE: tuple[Question, ...] = (
    _handbook("When is the boiler serviced?", "Heating", "every October"),
    _handbook("What temperature is the hallway thermostat at night?", "Heating", "19 degrees"),
    _handbook("What should I do if a radiator gurgles?", "Heating", "Bleed the upstairs radiator"),
    _handbook("Where is the filling loop valve?", "Heating", "under the boiler"),
    _handbook("What pressure should the boiler show when cold?", "Heating", "1.0 and 1.5 bar"),
    _handbook("Where do I turn off the water?", "Water", "main stop tap"),
    _handbook("Where is the water meter?", "Water", "beside the front gate"),
    _handbook("How do I stop the outside tap freezing?", "Water", "Drain the outdoor tap"),
    _handbook("How often does the softener need salt?", "Water", "every six weeks"),
    _handbook("How often should the kettle be descaled?", "Water", "once a month"),
    _handbook("Where is the spare shed key?", "Garden", "blue rain barrel"),
    _handbook("What fuel does the mower take?", "Garden", "unleaded petrol"),
    _handbook("When should the apple tree be pruned?", "Garden", "late January"),
    _handbook("How often is the compost turned?", "Garden", "every second Sunday"),
    _handbook("Where is the frost cloth?", "Garden", "blue tub in the loft"),
    _handbook("When are the gutters cleared?", "Roof and gutters", "cleared in November"),
    _handbook("How do I open the loft hatch?", "Roof and gutters", "long pole"),
    _handbook("Where are the spare roof tiles?", "Roof and gutters", "behind the garage"),
    _handbook("When was the chimney last swept?", "Roof and gutters", "in the spring"),
    _handbook("How is moss on the roof treated?", "Roof and gutters", "zinc strip"),
    _handbook("Where is the fuse box?", "Electrical", "cupboard under the stairs"),
    _handbook("Which circuit feeds the freezer?", "Electrical", "marked seven"),
    _handbook("When do we test the smoke alarms?", "Electrical", "first Saturday"),
    _handbook("Where is the carbon monoxide alarm?", "Electrical", "next to the boiler"),
    _handbook("Where are the spare fuses?", "Electrical", "top hall drawer"),
    _handbook("How often is the dishwasher filter cleaned?", "Appliances", "every two weeks"),
    _handbook("Where is the washing machine filter?", "Appliances", "lower front flap"),
    _handbook("Why does the oven click?", "Appliances", "grill is left open"),
    _handbook("When should the freezer be defrosted?", "Appliances", "finger thick"),
    _handbook("Where are the warranty cards?", "Appliances", "green folder"),
    Question(
        "What does the table on the invoice say the total is?", "invoice.pdf", 1, INVOICE_TOTAL
    ),
    Question("How much did the circulation pump cost?", "invoice.pdf", 1, "412.50"),
    Question("How much is the insurance premium?", "letter.docx", 1, "486.00"),
    Question("What is the excess for escape of water?", "letter.docx", 1, "350.00"),
    Question("What do we spend on groceries each month?", "budget.xlsx", 1, "620"),
    Question("What time does the ferry leave?", "slides.pptx", 3, "07:45"),
    Question("What is on the packing list?", "slides.pptx", 2, "waterproof jackets"),
    Question("When is the engineer coming?", "mail.eml", 1, "between 09:00 and 11:00"),
    Question("When should broad beans be sown?", "notes.md", 1, "February"),
    Question("When should the tomatoes be watered?", "notes.md", 1, "in the morning"),
)
