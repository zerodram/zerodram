"""sums.py: 40 problems with one number as the answer. The answers are calculated here, python3 sums.py shows them"""
from math import *
from fractions import Fraction as Fr
from datetime import date
from builtins import pow
def crt(*p): return next(n for n in range(1, 10**6) if all(n % m == r for r, m in p))
M = [
 ('A shirt costs 45 euros after a discount of 25%. What did it cost before, in euros?', 45 / .75),
 ('A cyclist rides 36 km at 18 km/h and back at 12 km/h. What is the average speed for the whole trip in km/h?', 72 / (2 + 3)),
 ('What is the sum of all multiples of 3 or 5 below 100?', sum(n for n in range(100) if n % 3 == 0 or n % 5 == 0)),
 ('How many different words, with or without meaning, can be formed with all letters of BANANA?', factorial(6) / factorial(3) / 2),
 ('A rectangle has a perimeter of 34 cm and a diagonal of 13 cm. What is its area in square centimetres?', (17**2 - 169) / 2),
 ('What is the remainder of 7 to the power of 100 when divided by 13?', pow(7, 100, 13)),
 ('A bank pays 3% interest per year, compounded yearly. How many euros are there after 5 years if 2000 euros are paid in at the beginning? Round to cents.', round(2000 * 1.03**5, 2)),
 ('What is the greatest common divisor of 1071 and 462?', gcd(1071, 462)),
 ('Two fair dice are thrown. What is the probability that the product of the numbers is even? Give a decimal number.', .75),
 ('The numbers x and y satisfy x + y = 10 and x*y = 21. What is x^3 + y^3?', 27 + 343),
 ('What is the area enclosed by the curves y = x^2 and y = 2x? Give a decimal number with four digits after the point.', 4 / 3),
 ('What is the determinant of the matrix [[2, -1, 0], [1, 3, 4], [0, 5, -2]]?', 2 * (3 * -2 - 4 * 5) + 1 * (1 * -2 - 0)),
 ('A pump empties a pool in 6 hours, another one in 9 hours. How many hours do they need together?', 1 / (1 / 6 + 1 / 9)),
 ('How many integers from 1 to 1000 are divisible by neither 2 nor 5?', sum(n % 2 != 0 and n % 5 != 0 for n in range(1, 1001))),
 ('What is the value of the sum 1/(1*2) + 1/(2*3) + ... + 1/(49*50)? Give a decimal number.', 1 - 1 / 50),
 ('In a class of 30 pupils 18 play football, 15 play tennis and 7 play both. How many play neither?', 30 - 18 - 15 + 7),
 ('What is the smallest positive integer that leaves remainder 1 when divided by 4, 2 when divided by 5 and 3 when divided by 7?', crt((1, 4), (2, 5), (3, 7))),
 ('A ladder of 6.5 m leans against a wall. Its foot is 2.5 m away from the wall. How high does it reach, in metres?', 6),
 ('Solve for x: 3^(2x-1) = 243.', 3),
 ('A committee of 3 is chosen from 5 women and 4 men. In how many ways can it have at least one man?', comb(9, 3) - comb(5, 3)),
 ('The derivative of f(x) = x^3 * e^x at x = 1 is a multiple of e. What is the factor?', 4),
 ('What is the sum of the interior angles of a polygon with 12 sides, in degrees?', 1800),
 ('A car uses 6.4 litres per 100 km. How many litres does it need for 285 km?', 6.4 * 2.85),
 ('What is the median of 12, 7, 3, 14, 9, 21, 5, 10?', 9.5),
 ('A sequence begins with 2 and every term is three times the one before it minus 1. What is the sixth term?', (lambda f: f(f))(lambda f, a=2, n=5: a if n == 0 else f(f, 3 * a - 1, n - 1))),
 ('How many zeros are there at the end of 125 factorial?', 25 + 5 + 1),
 ('What is the distance between the points (1, 2, 3) and (4, 6, 15)?', 13),
 ('An urn has 4 white and 6 black balls. Two are drawn without putting the first one back. What is the probability that both are black? Give a decimal number with four digits.', 6 / 10 * 5 / 9),
 ('What is the value of 2/3 + 3/4 - 5/6? Give a decimal number with four digits.', 2 / 3 + 3 / 4 - 5 / 6),
 ('A cone has a radius of 3 cm and a height of 7 cm. What is its volume in cubic centimetres? Give two digits after the point.', pi * 9 * 7 / 3),
 ('What is the largest prime factor of 13195?', 29),
 ('Tom is three times as old as Lisa. In 12 years he will be twice as old as she is then. How old is Lisa now?', 12),
 ('The line through (2, 3) and (6, 11) meets the y-axis at which value of y?', -1),
 ('Un negozio vende 3 penne e 2 quaderni a 8 euro, 5 penne e 1 quaderno a 7,50 euro. Quanto costa un quaderno, in euro?', (5 * 8 - 3 * 7.5) / 7),
 ('Un treno parte alle 8:15 e arriva alle 11:03 dopo 238 km. Qual è la velocità media in km/h?', 238 / 2.8),
 ('Quanti litri di acqua servono per diluire 2 litri di una soluzione al 15% fino al 6%?', 3),
 ('In quanti modi si possono mettere in fila 7 libri diversi se due di essi devono stare vicini?', 2 * factorial(6)),
 ('Convert the binary number 1101101 to decimal.', 0b1101101),
 ('How many days are there from 15 February 2024 to 10 May 2024, not counting the first day?', (date(2024, 5, 10) - date(2024, 2, 15)).days),
 ('The sum of three consecutive odd numbers is 141. What is the largest of them?', 49),
]
import re
def number(text):
    """The number that an answer ends with"""
    t = text.replace('**', '').replace('\\,', '').replace('{,}', '').replace('$', '').replace('\u202f', '').replace('\u00a0', ' ').replace('−', '-'); at = [m.end() for m in re.finditer(r'(?i)(answer|risposta)\s*:?\s*', t)]; t = t[at[-1]:] if at else t.strip().split('\n')[-1]
    f = re.search(r'\\d?frac\{(-?[\d.]+)\}\{([\d.]+)\}', t) or re.search(r'(-?\d+)\s*/\s*(\d+)', t)
    if f: return float(f[1]) / float(f[2])
    n = re.findall(r'-?\d[\d.,]*', t)
    if not n: return None
    x = n[0].rstrip('.,'); x = x.replace(',', '') if re.fullmatch(r'-?\d{1,3}(,\d{3})+(\.\d+)?', x) else x.replace(',', '.')
    try: return float(x)
    except ValueError: return None
def right(text, want): n = number(text); return n is not None and abs(n - float(want)) <= max(6e-5, 6e-5 * abs(float(want))) + (.0051 if want != int(want) and abs(want) > 5 else 0)
if __name__ == '__main__':
    print(len(M), [round(float(x[1]), 4) for x in M]); print([number(x) for x in ('Answer: 1,234.5', '**Answer: 60**', 'Answer: \\(\\frac{4}{3}\\)', 'Answer: 2,50', 'so it is\nAnswer: −26 cm', 'Answer: 1/3')])
