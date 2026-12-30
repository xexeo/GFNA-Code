// Independent enumeration by 15 observed outcomes. Run with Node.js.
const cells = [];
const target = [{3: 4, 4: 4, 5: 8, 6: 6, 7: 4, 8: 2, 9: 2},
                {2: 2, 6: 2, 8: 2}];
for (let s = 2; s <= 12; ++s) {
    const d = 1 - s % 2;
    const count = 6 - Math.abs(7 - s) - d;
    if (count) cells.push([s, 0, count]);
    if (d) cells.push([s, 1, 1]);
}
cells.sort((a,b) => b[2] - a[2] || a[0] - b[0]);
let solutions = 0, ties = 0, best = Infinity, changes = 37, winner;
const moves = [];
function search(i, inversions, changed, edited) {
    if (i === cells.length) {
        solutions++;
        changes = Math.min(changes, changed);
        const score = inversions * 10000 + changed * 100 + edited;
        if (score < best) {
            best = score;
            winner = moves.slice();
            ties = 0;
        }
        if (score === best) ties++;
        return;
    }
    const [sum, flag, count] = cells[i];
    for (const key of Object.keys(target[flag])) {
        const move = Number(key);
        if (target[flag][move] < count) continue;
        let extra = 0;
        for (let j = 0; j < i; j++) {
            if (cells[j][1] === flag &&
                (cells[j][0]-sum)*(moves[j]-move) < 0) extra++;
        }
        moves[i] = move;
        target[flag][move] -= count;
        search(i+1, inversions + extra, changed + (sum === move ? 0 : count),
               edited + Number(sum !== move));
        target[flag][move] += count;
    }
}
search(0, 0, 0, 0);
if (solutions !== 116640 || best !== 13212 || ties !== 1 || changes !== 27)
    throw Error("Unexpected mapping statistics");
const result = cells.map(([s,d,k],i) => [s,d,k,winner[i]])
                    .sort((a,b) => a[0]-b[0] || a[1]-b[1]);
console.log("total,double,rolls,move");
for (const r of result) console.log(r.join(","));
