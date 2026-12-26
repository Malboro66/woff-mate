"""The lines of the twenty encounters, from docs/architecture/rpg-encounters.md. None is generated.

The maintainer approved them on 2026-12-26, and a change needs his review. A test keeps both places equal.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Lines:
    openings: tuple[str, str]
    """What he says the first time that the encounter is offered, and every later time."""
    answers: tuple[str, str, str]
    replies: tuple[str, str, str]
    own_way: Mapping[int, str] = field(default_factory=dict)
    """What replaces a reply when the answer meets his character, by the number of the answer."""


LINES: Mapping[int, Lines] = {
    1: Lines(  # The empty bed.
        ("{name} is gone. Somebody has to write the letter.",
         "I keep looking for {name} at the table. The letter is still not written."),
        ("We will write it together.",
         "Let the adjutant do it. It is his duty.",
         "I would rather not speak of him."),
        ("Thank you. I could not find the first word alone.",
         "Very well. I shall see that it is done.",
         "No. I see that."),
        {3: "Then he had few friends here, it seems."},
    ),
    2: Lines(  # Back on the field.
        ("It is good to have you back. I kept your place in the shed.",
         "There you are. Nobody else was allowed to touch your things."),
        ("Show me everything that has changed.",
         "Good. What is ready to fly?",
         "I hope the engine was better kept than I was."),
        ("Come, then. We start with the engine.",
         "Come. I will show you.",
         "It was. You may check it yourself."),
        {2: "Everything on the list is ready. I made sure of it."},
    ),
    3: Lines(  # The new rank.
        ("Your papers have come. The others will be watching to see if you change.",
         "It is signed and stamped. Rank changes some men, and the others know it."),
        ("Then tell me when I do.",
         "I will do what the rank asks.",
         "They had better get used to it."),
        ("I will. You may not like it, but I will.",
         "That is all anybody can ask.",
         "They will. One gets used to most things."),
        {2: "Good. That is what the rank is for."},
    ),
    4: Lines(  # A hard landing.
        ("I have a machine to make ready for you, and I keep thinking of the last one. Will you go over it with me?",
         "I have been over the machine twice. A third time would go better with two of us."),
        ("Every wire. Fetch a lamp.",
         "I trust your work.",
         "Just get on with it."),
        ("Good. You hold the lamp, and I will talk.",
         "Then I will not let you down.",
         "As you say."),
        {2: "Trust is kind. A second pair of eyes is better."},
    ),
    5: Lines(  # A short table.
        ("I am going to wait outside a while, in case somebody still comes in. Will you stay?",
         "I do not feel like going in yet. Somebody may still come. Will you wait too?"),
        ("I will wait with you.",
         "Wake me if there is news.",
         "Waiting brings nobody home."),
        ("Good. It is easier with two.",
         "I will.",
         "Perhaps not. I will wait all the same."),
        {2: "Yes, one of us should be fit for tomorrow."},
    ),
    6: Lines(  # They confirmed it.
        ("Your victory is official. They will want the story tonight. How will you tell it?",
         "So it counts now. They are all asking me what happened. What shall I tell them?"),
        ("As the work of the whole flight.",
         "Exactly as it happened.",
         "With a little more fire than it had."),
        ("They will like that. So do I.",
         "That is the best way to tell it.",
         "It will be a good story, at least."),
        {3: "Tell it as you like. I would."},
    ),
    7: Lines(  # The refused claim.
        ("Your claim has come back refused. I must file it tonight.",
         "I am sorry. They have not allowed your claim."),
        ("File it. It is not your doing.",
         "Note that I disagree.",
         "Perhaps it was badly written up."),
        ("Thank you. Most people shout at me first.",
         "I will add a line. It will change nothing.",
         "I wrote what I was given."),
        {2: "Then put it in proper form, and I will send it on."},
    ),
    8: Lines(  # More than a name.
        ("We fly together often now, and I know little more than your name.",
         "We have been up together a good few times now. It is odd that we never talk."),
        ("Then sit down. We have time.",
         "You know how I fly. That is enough.",
         "It is easier not to know people here."),
        ("Good. I was beginning to think you did not sit.",
         "Then I will learn the rest in the air.",
         "That may be. It is lonelier too."),
        {2: "That suits me. I am no great talker."},
    ),
    9: Lines(  # A favour returned.
        ("You kept me company that night. Go and rest. I will see to your things.",
         "I have not forgotten that evening. Tonight it is my turn. Go to bed."),
        ("Thank you. I will not forget it.",
         "We will do it together, then.",
         "I can manage by myself."),
        ("Nor will I. Off you go.",
         "Two of us, then. It will not take long.",
         "I am sure you can. That was not the point."),
        {2: "If you like. You need not make a habit of it."},
    ),
    10: Lines(  # What you said.
        ("I have been thinking about what you said to me the other day.",
         "There is something you said that I have not been able to put down."),
        ("I was wrong to say it.",
         "It was a bad day.",
         "I meant it."),
        ("Then it is forgotten. Nearly.",
         "We all have those.",
         "I thought so. Now I know."),
        {3: "At least you say it to my face."},
    ),
    11: Lines(  # As you told me.
        ("You told me what you wanted of me in a fight. Is it still what you want?",
         "About a fight, and what you asked of me. Do you still think the same?"),
        ("Yes, and I trust you with it.",
         "Tell me what you would change.",
         "I had forgotten I said it."),
        ("Then I will hold to it.",
         "I will think about it, and tell you honestly.",
         "I had not."),
        {1: "Then I will do exactly that."},
    ),
    12: Lines(  # Whose side.
        ("I hear that you took a side the other day. It was not mine.",
         "The other day you had to choose between two of us. I was the other one."),
        ("Let me hear your side now.",
         "I said what I thought was right.",
         "It is settled. Leave it."),
        ("It is not a long story. Thank you for asking.",
         "Then I know where I stand.",
         "As you wish."),
        {2: "Good. I prefer a man who says so."},
    ),
    13: Lines(  # Still hands.
        ("Your hands are not still. I will not tell anybody.",
         "You have spilled half of that cup. It is all right. Nobody saw."),
        ("It is worse at night.",
         "It is only the cold.",
         "Look to your own hands."),
        ("It is for most of us. Come and find me when it is.",
         "Yes. It must be the cold.",
         "I do. Every evening."),
        {1: "I see. Be sure it does not follow you up there."},
    ),
    14: Lines(  # Sit down first.
        ("You look worn out. Sit a moment. The machine can wait, and so can they.",
         "When did you last sit down? I mean without an engine running."),
        ("Ten minutes, then. Join me.",
         "Later. Let us finish.",
         "See to the engine, not to me."),
        ("Good. The box by the wall is the best seat we have.",
         "As you like. Mind your hands.",
         "I see to both. That is the work."),
        {2: "Right. The sooner done, the sooner you sleep."},
    ),
    15: Lines(  # A quiet man.
        ("You have been quiet lately. I notice these things. It is half my work.",
         "I have counted your words today. It did not take long."),
        ("I could do with someone to talk to.",
         "It will pass.",
         "Then notice something else."),
        ("Then sit. The papers will not run away.",
         "It often does. My door is open all the same.",
         "I shall try. I have plenty to look at."),
        {1: "I am not the best man for it. But sit, if you like."},
    ),
    16: Lines(  # What I do all day.
        ("You never ask what I do while you are up there.",
         "People think a mechanic sleeps when the machine is away."),
        ("Then tell me. All of it.",
         "You wait, I suppose.",
         "As long as it flies, I need not know."),
        ("All of it? Then get comfortable.",
         "Mostly. It is the longest part of the day.",
         "It flies because somebody knows."),
        {1: "There is not much to tell. But I will show you."},
    ),
    17: Lines(  # If it comes to a fight.
        ("If it comes to a fight, do I stay with you or go after them?",
         "I want to ask before we need the answer. In a fight, do we keep together?"),
        ("Stay with me. We go home together.",
         "Use your own judgment.",
         "Look after yourself. I shall."),
        ("Together, then. I am glad of it.",
         "I will try to have some.",
         "That is clear, at least."),
        {1: "Together. If you say so.", 2: "Good. That is all I wanted to hear."},
    ),
    18: Lines(  # Between the two.
        ("The adjutant wants the forms before the engines. Will you speak to him for me?",
         "I have an engine in pieces, and the adjutant wants a form about it. Would you have a word with him?"),
        ("I will. The engines come first.",
         "Settle it between you.",
         "He is right. Do the forms."),
        ("Thank you. He listens to you more than to me.",
         "We have been settling it for a long time.",
         "Then he shall have his forms."),
        {1: "Thank you. I would sooner he had given way by himself."},
    ),
    19: Lines(  # Awake.
        ("I do not sleep much. Are you awake too?",
         "I heard you turn over. I cannot sleep either."),
        ("I will sit up with you.",
         "Try to think of something else.",
         "One of us should sleep."),
        ("Good. We need not talk.",
         "I have tried most things.",
         "Then let it be you."),
        {3: "You are right. It should be both of us."},
    ),
    20: Lines(  # The reports.
        ("There are more reports than evening left. Could you spare me an hour?",
         "I have a pile here that is taller than I am. Is your evening free?"),
        ("Give me half of them.",
         "Half an hour, no more.",
         "I fly. You write."),
        ("You are a good man. Take the thinner half.",
         "Half an hour is a great deal, to a pile like this.",
         "So I do. Every night."),
        {2: "Half an hour. I see. I will note that I did the rest."},
    ),
}
# When the adjutant himself speaks of the empty bed.
_ADJUTANT_BED = Lines(
    LINES[1].openings,
    (LINES[1].answers[0], "It is your duty, I think.", LINES[1].answers[2]),
    (LINES[1].replies[0], "Yes. I suppose it is.", LINES[1].replies[2]),
    LINES[1].own_way,
)
CLOSED = {
    "E": "You are too exhausted for this.",
    "O": "Your nerves will not allow it.",
    "B": "You have no heart for this.",
}


def lines_of(encounter: int, role: str) -> Lines:
    """The lines of one encounter, for the man who speaks."""
    return _ADJUTANT_BED if encounter == 1 and role == "adjutant" else LINES[encounter]
