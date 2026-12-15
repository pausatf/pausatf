<?php
/**
 * Shared lookups for the two archived club directories.
 *
 * @package PAUSATF_Legacy
 */

/**
 * A missing number selects the club list. Accept leading zeroes in a club ID.
 *
 * @param string|int $number Club number from a listing or a request.
 * @return int
 */
function pausatf_club_number( $number ) {
	if ( '' === $number ) {
		return 0;
	}
	if ( is_int( $number ) && $number >= 0 ) {
		return $number;
	}
	if ( ! is_string( $number ) || ! ctype_digit( $number ) ) {
		die( 'Invalid club number.' );
	}
	$digits = ltrim( $number, '0' );
	if ( '' !== $digits && false === filter_var( $digits, FILTER_VALIDATE_INT ) ) {
		die( 'Invalid club number.' );
	}
	return (int) $digits;
}

/**
 * Stop on database failure without including query details in the response.
 */
function fail_sql() {
	die( 'Unable to load club information.' );
}

/**
 * Fetch a single club using the current directory's database adapter.
 *
 * @param int|string $number Club identifier.
 * @return array
 */
function get_club_info( $number ) {
	$club_no = pausatf_club_number( $number );
	$row     = pausatf_fetch_club_record( 'select * FROM tblCLUBS where club_no = ' . (int) $club_no );
	if ( ! $row ) {
		die( 'Could not find a club with that number in the database.' );
	}
	return $row;
}
