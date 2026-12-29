"""Offline sample data (used when Wikipedia is unreachable or for tests).

Texts are short factual paragraphs written for this prototype in the style of Wikipedia
intros. Rank/view numbers are ILLUSTRATIVE placeholders and are labelled "sample" in the UI.
Images are our own schematic drawings in static/factory/sample/.
"""
import datetime as dt

IMG = "/static/factory/sample/{}.svg"
SAMPLE_DATE = dt.date(2026, 12, 20)

SAMPLE_TOPICS = [
    dict(wiki_title="Moon", title="Moon", rank=1, views=812000, img="moon",
         description="Earth's only natural satellite",
         extract=("The Moon is Earth's only natural satellite. It orbits Earth at an average distance of 384,400 kilometres. "
                  "The Moon takes about 27 days to complete one orbit around Earth. Its diameter is about 3,474 kilometres, roughly one quarter of the diameter of Earth. "
                  "The first crewed landing on the Moon took place in 1969 during the Apollo 11 mission. "
                  "Neil Armstrong and Buzz Aldrin walked on the surface, while Michael Collins remained in lunar orbit. "
                  "The Moon's gravity causes the tides in Earth's oceans. "
                  "Its surface is covered with craters, such as Tycho and Copernicus, formed by ancient impacts.")),
    dict(wiki_title="Mount_Everest", title="Mount Everest", rank=2, views=640000, img="everest",
         description="Earth's highest mountain above sea level",
         extract=("Mount Everest is Earth's highest mountain above sea level. Its summit stands at 8,849 metres, according to a 2020 survey by Nepal and China. "
                  "The mountain lies in the Himalayas on the border between Nepal and China. "
                  "Edmund Hillary and Tenzing Norgay made the first confirmed ascent in 1953. "
                  "The mountain is called Sagarmatha in Nepali and Chomolungma in Tibetan. "
                  "Climbers usually attempt the summit from the Nepalese side, starting at Base Camp at about 5,364 metres. "
                  "Most ascents take place in May, when the weather is calmer.")),
    dict(wiki_title="Marie_Curie", title="Marie Curie", rank=3, views=455000, img="curie",
         description="Polish-French physicist and chemist",
         extract=("Marie Curie was a physicist and chemist born in Warsaw in 1867. "
                  "She conducted pioneering research on radioactivity together with her husband Pierre Curie. "
                  "Curie discovered the elements polonium and radium in 1898. "
                  "She won the Nobel Prize in Physics in 1903, shared with Pierre Curie and Henri Becquerel. "
                  "In 1911 she won the Nobel Prize in Chemistry, becoming the first person to win Nobel Prizes in two different sciences. "
                  "She died in 1934 and was later buried in the Panthéon in Paris.")),
    dict(wiki_title="Tokyo", title="Tokyo", rank=4, views=390000, img="tokyo",
         description="Capital of Japan",
         extract=("Tokyo is the capital of Japan and one of the most populous metropolitan areas in the world. "
                  "The city was originally a fishing village called Edo. "
                  "In 1603 Tokugawa Ieyasu established the Tokugawa shogunate there, and Edo grew into a major city. "
                  "The imperial capital moved from Kyoto to Edo in 1868, and the city was renamed Tokyo. "
                  "Tokyo hosted the Summer Olympic Games in 1964. "
                  "It hosted them again in 2021, after the 2020 Games were postponed. "
                  "Tokyo Tower, completed in 1958, is 333 metres tall.")),
    dict(wiki_title="Chess", title="Chess", rank=5, views=310000, img="chess",
         description="Strategy board game for two players",
         extract=("Chess is a board game for two players. It is played on a square board of 64 squares arranged in an 8 by 8 grid. "
                  "Each player begins with 16 pieces: one king, one queen, two rooks, two bishops, two knights and eight pawns. "
                  "The game developed from an Indian game called chaturanga around the 6th century. "
                  "The goal is to checkmate the opponent's king. "
                  "The International Chess Federation, known as FIDE, was founded in 1924. "
                  "In 1997 the computer Deep Blue defeated world champion Garry Kasparov in a match.")),
    dict(wiki_title="Python_(programming_language)", title="Python (programming language)", rank=6, views=270000, img="python",
         description="High-level programming language",
         extract=("Python is a high-level programming language created by Guido van Rossum. It was first released in 1991. "
                  "The language emphasizes code readability and uses significant indentation. "
                  "Python is named after the British comedy group Monty Python, not the snake. "
                  "Python 3.0 was released in 2008 and was not fully backward compatible with Python 2. "
                  "Python is widely used for web development, data science and automation.")),
]
SAMPLE_POOL_IMAGES = {t["title"]: IMG.format(t["img"]) for t in SAMPLE_TOPICS}
