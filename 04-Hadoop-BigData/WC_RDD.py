from pyspark import SparkContext

sc = SparkContext("local", "WordCount")

# Read input file from HDFS
rdd = sc.textFile("batch24nov/visakh/data.txt")

# Split lines into words
words = rdd.flatMap(lambda line: line.split(" "))

# Convert words into (word, 1) pairs
word_pairs = words.map(lambda word: (word.lower(), 1))

# Count each word
word_count = word_pairs.reduceByKey(lambda a, b: a + b)

# Display result
for word, count in word_count.collect():
    print(word, count)

sc.stop()