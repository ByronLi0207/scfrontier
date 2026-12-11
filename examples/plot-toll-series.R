args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 3L) {
    stop("Usage: Rscript examples/plot-toll-series.R SERIES.csv TOLL-MONTH OUTPUT.png", call. = FALSE)
}
input <- args[1L]
output <- args[3L]
if (!grepl("\\.png$", output, ignore.case = TRUE) || file.exists(output)) {
    stop(sprintf("%s: choose a new output path ending in .png.", output), call. = FALSE)
}
if (!dir.exists(dirname(output))) {
    stop(sprintf("%s: choose a path in an existing folder.", output), call. = FALSE)
}

stop_at <- function(line, column, message) {
    stop(sprintf("%s: line %d, column %s: %s", input, line, column, message), call. = FALSE)
}
as_month <- function(labels) {
    monthly <- grepl("^[0-9]{4}-[0-9]{2}$", labels)
    labels[monthly] <- paste0(labels[monthly], "-01")
    dates <- as.Date(rep(NA_character_, length(labels)))
    formats <- c("^[0-9]{4}-[0-9]{2}-[0-9]{2}$" = "%Y-%m-%d",
                 "^[0-9]{4}/[0-9]{1,2}/[0-9]{1,2}$" = "%Y/%m/%d",
                 "^[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}$" = "%m/%d/%Y")
    for (pattern in names(formats)) {
        matching <- grepl(pattern, labels)
        dates[matching] <- as.Date(labels[matching], formats[[pattern]])
    }
    as.Date(format(dates, "%Y-%m-01"))
}

records <- readLines(input, encoding = "UTF-8", warn = FALSE)
if (length(records)) records[1L] <- sub("^\ufeff", "", records[1L])
line_numbers <- which(nzchar(trimws(records)))
if (!length(line_numbers)) stop_at(1L, 1L, "Add a header from --export-series.")
records <- records[line_numbers]
connection <- textConnection(records, encoding = "UTF-8")
fields <- count.fields(connection, sep = ",", quote = '"', comment.char = "")
close(connection)
bad <- which(is.na(fields) | fields != fields[1L])
if (length(bad)) {
    row <- bad[1L]
    column <- if (is.na(fields[row])) 1L else min(fields[row], fields[1L]) + 1L
    stop_at(line_numbers[row], column, "Match the header and quote values containing commas.")
}
series <- read.csv(text = records, colClasses = "character", check.names = FALSE,
                   na.strings = NULL, encoding = "UTF-8")
names(series) <- chartr("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz",
                        gsub("[[:space:]_]+", "_", trimws(names(series))))
for (field in c("period", "treated", "synthetic", "treated_unit", "units")) {
    if (sum(names(series) == field) != 1L) {
        stop_at(line_numbers[1L], field, sprintf("Include one %s header from --export-series.", field))
    }
}
if (nrow(series) < 2L) stop_at(line_numbers[1L] + 1L, "period", "Include at least two months.")

check_rows <- function(invalid, column, message) {
    row <- which(invalid)[1L]
    if (!is.na(row)) stop_at(line_numbers[row + 1L], column, message)
}
months <- as_month(trimws(series$period))
check_rows(is.na(months), "period", "Use a valid month or date such as 2026-01 or 01/31/2026.")
check_rows(duplicated(months), "period", "Keep one row per month.")
toll <- as_month(trimws(args[2L]))
if (is.na(toll) || toll < min(months) || toll > max(months)) {
    stop(sprintf("%s: toll month %s must be a valid month within the series (YYYY-MM).",
                 input, args[2L]), call. = FALSE)
}
for (field in c("treated_unit", "units")) {
    labels <- trimws(series[[field]])
    check_rows(!nzchar(labels) | labels != labels[1L], field, "Use one nonempty value throughout the series.")
    series[[field]] <- labels
}
for (field in c("treated", "synthetic")) {
    values <- trimws(series[[field]])
    grouped <- grepl("^[+-]?[1-9][0-9]{0,2}(,[0-9]{3})+(\\.[0-9]+)?$", values)
    values[grouped] <- gsub(",", "", values[grouped], fixed = TRUE)
    values <- suppressWarnings(as.numeric(values))
    check_rows(!is.finite(values), field, "Use a number with a decimal point or standard thousands groups.")
    series[[field]] <- values
}

screenline <- series$treated_unit[1L]
units <- series$units[1L]
ordered <- order(months)
png(gsub("%", "%%", output, fixed = TRUE), width = 1200, height = 720, res = 120)
plot(months[ordered], series$treated[ordered], type = "l", lwd = 2,
     ylim = range(series$treated, series$synthetic), xlab = "Month", ylab = units,
     main = paste("Screenline", screenline))
lines(months[ordered], series$synthetic[ordered], col = "#176593", lty = 2, lwd = 2)
abline(v = toll, col = "#865318", lty = 3, lwd = 2)
legend("topleft", c("Observed", "Synthetic", paste("Toll starts", format(toll, "%Y-%m"))),
       col = c("black", "#176593", "#865318"), lty = 1:3, lwd = 2, bty = "n")
invisible(dev.off())
writeLines(enc2utf8(c(
    sprintf("Plotted observed and synthetic traffic for %s. Toll starts %s.", screenline, format(toll, "%Y-%m")),
    sprintf("Wrote plot to %s", output)
)), useBytes = TRUE)
