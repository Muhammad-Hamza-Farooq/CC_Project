// sample.sl - a SmartLang program that uses every feature of the language
// compile it with:  python main.py sample.sl   (python main.py alone opens the web workbench)

const int MAX_STUDENTS = 4;
float bonus = 1.5;

/* recursive function: n! */
int factorial(int n) {
    if (n <= 1) {
        return 1;
    }
    return n * factorial(n - 1);
}

float average(int a, int b, int c) {
    float sum = a + b + c;
    return sum / 3;
}

char grade(float marks) {
    if (marks >= 85.0) {
        return 'A';
    } else if (marks >= 70.0) {
        return 'B';
    } else if (marks >= 50.0) {
        return 'C';
    } else {
        return 'F';
    }
}

bool isEven(int x) {
    return x % 2 == 0;
}

int maxOf(int a, int b) {
    if (a > b) {
        return a;
    }
    return b;
}

int main() {
    int total = 0, passed = 0, i;
    float avg = average(72, 88, 91);
    char g = grade(avg + bonus);
    bool good = g == 'A' || g == 'B';

    for (i = 1; i <= MAX_STUDENTS; i++) {
        if (isEven(i) && !(i == 4)) {
            total = total + factorial(i);
        } else {
            total = total - 1;
        }
    }

    for (int k = 10; k > 0; k--) {
        int total = k * 2;
        passed = maxOf(passed, total);
    }

    int whole = (int) avg;
    int code = (int) g;
    char next = (char) (code + 1);
    float scaled = -bonus * whole;

    if (good && passed >= 20) {
        maxOf(whole, code);
    }
    return total;
}
