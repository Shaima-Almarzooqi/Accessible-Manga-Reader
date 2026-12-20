bank-picture-files = Pictures
bank-no-description = No description
bank-picture-from = { $about }, from { $source }
bank-character =
    { $name }, { $pictures ->
        [one] { $pictures } picture
       *[other] { $pictures } pictures
    }
bank-character-described =
    { $name }, described, { $pictures ->
        [one] { $pictures } picture
       *[other] { $pictures } pictures
    }
bank-pictures = Pictures of { $character_name }
bank-pictures-first-sent-ai =
    &Pictures of { $character_name }. The first one is the one sent to the AI:
bank-add-picture = &Add a picture...
bank-put-in-front = Make it the &first one
bank-remove-selected-picture = &Remove the selected picture
bank-choose-picture-from-list = Choose a picture from the list first.
bank-choose-picture = Choose a picture
bank-describe-picture-few-words = Describe this picture in a few words:
bank-add-picture-title = Add a picture
bank-could-not-copy-picture = Could not copy that picture: { $error }
bank-own-pictures = your own pictures
bank-remove = Remove { $describe_picture }?
bank-remove-picture = Remove a picture
bank-character-bank = Character bank: { $series_name }
bank-characters-these-sent-ai =
    &Characters in { $series_name }. These are sent to the AI so it can tell them apart:
bank-add-character = &Add a character...
bank-edit-selected-character = &Edit the selected character...
bank-pictures-selected-character = &Pictures of the selected character...
bank-remove-selected-character = &Remove the selected character
bank-choose-character-from-list = Choose a character from the list first.
bank-describe-few-words-optional = Describe { $got_name } in a few words (optional):
bank-add-character-title = Add a character
bank-already-series = { $name } is already in this series.
bank-edit-character = Edit a character
bank-remove-from-series = Remove { $name } from this series?
bank-remove-character = Remove a character
bank-series-book-belongs = &Series this book belongs to:
bank-or-type-new-series = Or type a &new series name:
bank-choose-series-or-type = Choose a series or type a name.
bank-books = Books in { $series_name }
bank-books-button = &Books in { $series_name }:
bank-book-in-series = { $title }, in { $current }
bank-name = Name:
