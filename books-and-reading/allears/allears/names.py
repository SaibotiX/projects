"""Names for tables: three plain words and a number, easy to say over the telephone."""

import secrets

WORDS = """acorn almond amber anchor apple apron arrow autumn badger baker barley basket beach beaver bell berry birch
biscuit blanket bonfire boot bottle branch bread brick bridge broom bucket butter button cabin candle canoe carpet carrot
castle cedar cellar chalk cherry chestnut chimney cider cinnamon clock cloud clover coal coat cobbler comet copper corner
cottage cotton cradle crane cricket crown cuckoo cupboard curtain cushion daisy dolphin donkey door dragon drum duck
eagle ember engine falcon feather fern ferry fiddle finch flag flute forest fountain fox garden garlic gate ginger glove
goose grape gravel hammer harbour hare harvest hazel hedge hen heron hill honey horse island ivory ivy jacket jam jasmine
kettle key kitchen kite ladder ladle lake lamp lantern lark lemon letter lily linen lion lizard magpie maple marble market
meadow melon mill mirror mitten moon morning moss mountain mouse mushroom mustard needle nest nettle north nutmeg oak
oar olive onion orange orchard otter oven owl oyster paddle painter pan paper parsley peach pear pebble pencil pepper
piano pickle pigeon pillow pine plum pocket pond poppy potato puddle pumpkin quilt rabbit radish rain raven ribbon
river robin rocket rooster rope rose saddle sailor salmon salt sand scarf seal shell shepherd shovel silver sister skate
sledge snail snow soap sparrow spider spoon spring squirrel stable star stone stove straw summer swallow swan table
tailor tea thimble thistle thunder tiger toast tower train trumpet tulip tunnel turnip turtle umbrella valley velvet
village violet violin wagon walnut water whale wheat whistle willow window winter wolf wood wool wren yellow""".split()


def new_code():
    return "-".join([*(secrets.choice(WORDS) for _ in range(3)), str(secrets.randbelow(90) + 10)])
