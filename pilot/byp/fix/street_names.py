"""American street names for made-up signs. ``scripts/street_names.py --pick`` writes this: no edits by hand.

Each is a real street in many towns, and yet at least 90 of 100 American homes have none within 25 miles.
So a sign that carries one says next to nothing about where the photo was taken (docs/made-up-names.md).
"""

_WORDS = {
    "St": (
        "Abel Abner Bracken Caleb Curlew Effie Elijah Ezra Gideon Goldie Hattie Hobbs Jonas Landon Levi Linus "
        "Lottie Micah Moses Nettie Noah Nora Prentiss Rufus Seth Stream Ursula Verna"
    ),
    "Ave": (
        "Abner Beckett Bracken Caleb Colton Creek Erwin Fred Goldie Hiram Hobbs Isaac Jesse Joel Jonas Kestrel "
        "Landon Lottie Minnie Neal Noah Oscar Otter Otto Pebble Percy Plover Rufus Seth Silas Tanner Ursula Verna "
        "Wilmot Wyatt Yarrow"
    ),
    "Rd": (
        "Abel Abner Ada Amos Caleb Clara Cora Curlew Elmer Elsie Ernest Erwin Esther Eva Ezra Felix Gideon Goldie "
        "Jonah Karl Kestrel Landon Lottie Luke Mabel Nellie Noah Oscar Percy Plover Purdy Quince Rufus Sarah Stella "
        "Thelma Verna Waite Wilma Wyman"
    ),
    "Dr": (
        "Abel Abner Amos Asa Bacon Beckett Curlew Cyrus Effie Elijah Enoch Erwin Ezra Gideon Giles Goldie Hattie "
        "Hiram Horace Hugh Jonas Josiah Linus Lottie Mabel Mather Micah Minnie Nellie Nettie Otto Purdy Rufus Seth "
        "Silas Stream Tansy Waite Whiting Zelda"
    ),
    "Ln": (
        "Abel Amos Bacon Cutler Effie Elijah Elliott Erwin Ezra Fred Giles Goddard Goldie Hawley Hiram Hobbs Homer "
        "Hooper Horace Hugh Jonah Josiah Leland Mabel Mather Neal Oscar Prentiss Seward Shelton Sibley Silas Stream "
        "Tansy Trumbull Ursula Wendell Whipple Whiting Wyman"
    ),
    "Ct": (
        "Abel Abner Amos Cora Cyrus Dwight Elmer Elsie Enoch Gideon Giles Hiram Jonah Jonas Karl Levi Mabel Mather "
        "Micah Nettie Nora Percy Rufus Selma Seward Silas Water Whipple Wilma Wilmot"
    ),
    "Way": (
        "Abel Ada Agnes Crosby Curlew Doyle Dwight Edwin Ella Elliott Eva Frank Hiram Hobbs Isaac Joel Jonas Louis "
        "Mather Percy Ripley Rowan Seymour Stream Vaughn"
    ),
    "Pl": (
        "Badger Colton Elsie Ernest Ezra Goddard Hawley Landon Lucy Nora Packard Rachel Rice Rowan Shelton Sibley "
        "Stiles Tanner Tansy Verna Wade Whiting Wilder Wilma Wyman"
    ),
    "Cir": (
        "Amos Bertha Caleb Chapin Dwight Elsie Fletcher Frank Hadley Isaac Mead Packard Reese Seth Shelton Tansy "
        "Tyson Wells Whipple Wiley"
    ),
    "Ter": (
        "Agnes Amos Atwood Burton Colby Dale Eugene Fred Haskell Jarvis Laura Lucy Philip Potter Tanner Weaver "
        "Wells Wilder Woodward Wyman"
    ),
}
US_STREETS = tuple(f"{word} {ending}" for ending, words in _WORDS.items() for word in words.split())
