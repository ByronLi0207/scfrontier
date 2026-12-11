args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 2L) {
    stop("Usage: Rscript examples/pivot-toll-ledger.R INPUT.csv OUTPUT.csv", call. = FALSE)
}
input <- args[1L]
output <- args[2L]
if (file.exists(output)) {
    stop(sprintf("%s: choose a new output path.", output), call. = FALSE)
}

stop_at <- function(line, column, message) {
    stop(sprintf("%s: line %d, column %s: %s", input, line, column, message), call. = FALSE)
}
lines <- readLines(input, encoding = "UTF-8", warn = FALSE)
if (length(lines)) lines[1L] <- sub("^\ufeff", "", lines[1L])
line_numbers <- which(nzchar(trimws(lines)))
if (!length(line_numbers)) stop_at(1L, 1L, "Add a CSV header and observations.")
lines <- lines[line_numbers]
connection <- textConnection(lines, encoding = "UTF-8")
fields <- count.fields(connection, sep = ",", quote = '"', comment.char = "")
close(connection)
if (anyNA(fields)) {
    stop_at(line_numbers[which(is.na(fields))[1L]], 1L,
            "Check the CSV quotes and keep each observation on a single line.")
}
mismatch <- which(fields != fields[1L])
if (length(mismatch)) {
    row <- mismatch[1L]
    stop_at(line_numbers[row], min(fields[row], fields[1L]) + 1L,
            "Match the number of fields in the header and quote numbers containing commas.")
}
ledger <- read.table(text = lines, sep = ",", quote = '"', comment.char = "",
                     header = FALSE, colClasses = "character", na.strings = NULL,
                     strip.white = TRUE, encoding = "UTF-8")
headers <- unlist(ledger[1L, ], use.names = FALSE)
normalized <- chartr("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz",
                     gsub("[[:space:]_]+", "_", trimws(headers)))
find_column <- function(names, optional = FALSE) {
    columns <- which(normalized %in% names)
    if (optional && !length(columns)) return(integer(0))
    if (length(columns) != 1L) {
        stop_at(line_numbers[1L], names[1L], paste("Include one header named", names[1L]))
    }
    columns
}
month_col <- find_column(c("report_month", "month"))
station_col <- find_column("screenline_id")
value_col <- find_column("avg_weekday_hgv")
rows <- which(Reduce(`|`, lapply(ledger, function(column) nzchar(trimws(column)))))
rows <- rows[rows != 1L]
if (!length(rows)) stop_at(line_numbers[1L] + 1L, 1L, "Add station-month observations.")
check_rows <- function(invalid, column, message) {
    row <- which(invalid)[1L]
    if (!is.na(row)) {
        label <- sprintf("%d (%s)", column, headers[column])
        stop_at(line_numbers[rows[row]], label, message)
    }
}

month <- trimws(ledger[rows, month_col])
month_only <- grepl("^[0-9]{4}-[0-9]{2}$", month)
month[month_only] <- paste0(month[month_only], "-01")
dates <- as.Date(rep(NA_character_, length(month)))
formats <- c("^[0-9]{4}-[0-9]{2}-[0-9]{2}$" = "%Y-%m-%d",
             "^[0-9]{4}/[0-9]{1,2}/[0-9]{1,2}$" = "%Y/%m/%d",
             "^[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}$" = "%m/%d/%Y")
for (pattern in names(formats)) {
    matching <- grepl(pattern, month)
    dates[matching] <- as.Date(month[matching], formats[[pattern]])
}
check_rows(is.na(dates) | format(dates, "%Y") == "0000", month_col,
           "Use a valid month or date such as 2026-01 or 01/31/2026.")
month <- format(dates, "%Y-%m")
station <- trimws(ledger[rows, station_col])
check_rows(!nzchar(station), station_col, "Fill in the original screenline ID.")
key <- data.frame(month, station)
check_rows(duplicated(key), station_col, "Keep one observation per screenline and month.")

for (field in c("vehicle_class", "unit")) {
    column <- find_column(field, optional = TRUE)
    if (length(column)) {
        labels <- tolower(gsub("[[:space:]]+", " ", trimws(ledger[rows, column])))
        check_rows(!nzchar(labels), column, "Fill in the missing value.")
        check_rows(labels != labels[1L], column, paste("Keep one", field, "throughout the ledger."))
    }
}

value <- trimws(ledger[rows, value_col])
grouped <- grepl("^[+]?[1-9][0-9]{0,2}(,[0-9]{3})+(\\.[0-9]+)?$", value)
value[grouped] <- gsub(",", "", value[grouped], fixed = TRUE)
decimal <- grepl("^[+]?([0-9]+(\\.[0-9]*)?|\\.[0-9]+)([eE][+-]?[0-9]+)?$", value)
check_rows(!decimal | !is.finite(suppressWarnings(as.numeric(value))), value_col,
           "Enter a nonnegative number with a decimal point or standard thousands groups.")

months <- sort(unique(month), method = "radix")
stations <- unique(station)
if (length(stations) < 2L) {
    check_rows(rep(TRUE, length(station)), station_col, "Include at least two screenlines.")
}
counts <- matrix(NA_character_, nrow = length(months), ncol = length(stations))
counts[cbind(match(month, months), match(station, stations))] <- value
missing <- which(is.na(counts), arr.ind = TRUE)
if (nrow(missing)) {
    gap_month <- months[missing[1L, 1L]]
    gap_station <- stations[missing[1L, 2L]]
    stop_at(line_numbers[rows[match(gap_month, month)]], station_col,
            sprintf("Add the observation for screenline %s in %s.", gap_station, gap_month))
}
# Write a UTF-8 BOM for Excel and preserve the station keys in any locale.
header <- paste0('"', gsub('"', '""', c("month", stations), fixed = TRUE), '"')
connection <- file(output, open = "wb")
writeLines(enc2utf8(paste0("\ufeff", paste(header, collapse = ","))), connection, useBytes = TRUE)
write.table(cbind(months, counts), connection, sep = ",", row.names = FALSE, col.names = FALSE)
close(connection)
cat(sprintf("Converted %d observations to %d months and %d screenlines.\n",
            length(value), length(months), length(stations)))
cat(sprintf("Wrote panel to %s\n", output))
