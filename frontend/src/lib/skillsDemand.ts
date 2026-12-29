// Below this many tracked offers, "N% of offers" reads as a far stronger
// market signal than one or two tracked offers actually support — e.g. a
// single offer mentioning a skill is a real "100% of offers" but tells you
// nothing about the market. Below the threshold, each skill's raw count is
// shown instead ("1 of 1 tracked offer").
export const MIN_RELIABLE_OFFERS = 10

export function skillShare(countedOffers: number, count: number): string {
  return countedOffers < MIN_RELIABLE_OFFERS
    ? `${count} of ${countedOffers} tracked offer${countedOffers === 1 ? "" : "s"}`
    : `${Math.round((100 * count) / countedOffers)}% of offers`
}
