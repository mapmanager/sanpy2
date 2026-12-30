// NumPy gradient with coordinate spacing and first-order endpoints. mV/s -> mV/ms.
export function gradient(x: number[], y: number[]) {
    return y.map((v,i) => {
        const a = x[i]-x[i-1], b = x[i+1]-x[i];
        if (!i) return (y[1]-v)/b/1000;
        if (i === y.length-1) return (v-y[i-1])/a/1000;
        return ((v-y[i-1])*b/a + (y[i+1]-v)*a/b)/(a+b)/1000;
    });
}
