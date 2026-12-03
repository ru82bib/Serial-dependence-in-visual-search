library(tidyverse)
library(ez)
library(hdf5r)
library(cowplot)
library(dplyr)
library(purrr)
library(ggplot2)
source("functions.R")

# ---- Load data ----

et_data_files <- c('eye-tracking/001_eye_tracking_exp_2021_Nov_08_0830.hdf5',
                   'eye-tracking/002_eye_tracking_exp_2021_Nov_06_1955.hdf5',
                   'eye-tracking/003_eye_tracking_exp_2021_Nov_08_1002.hdf5',
                   'eye-tracking/004_eye_tracking_exp_2021_Nov_08_1130.hdf5',
                   'eye-tracking/005_eye_tracking_exp_2021_Nov_08_1304.hdf5',
                   'eye-tracking/006_eye_tracking_exp_2021_Nov_08_1505.hdf5',
                   'eye-tracking/007_eye_tracking_exp_2021_Nov_08_1616.hdf5',
                   'eye-tracking/008_eye_tracking_exp_2021_Nov_08_1735.hdf5',
                   'eye-tracking/009_eye_tracking_exp_2021_Nov_08_1913.hdf5',
                   'eye-tracking/010_eye_tracking_exp_2021_Nov_09_1137.hdf5',
                   'eye-tracking/011_eye_tracking_exp_2021_Nov_09_1400.hdf5',
                   'eye-tracking/012_eye_tracking_exp_2021_Nov_10_1011.hdf5',
                   'eye-tracking/013_eye_tracking_exp_2021_Nov_10_1137.hdf5',
                   'eye-tracking/014_eye_tracking_exp_2021_Nov_10_1340.hdf5',
                   'eye-tracking/015_eye_tracking_exp_2021_Nov_10_1439.hdf5')

b_data_files <- c('behavioral/001_eye_tracking_exp_2021_Nov_08_0830.csv',
                  'behavioral/002_eye_tracking_exp_2021_Nov_06_1955.csv',
                  'behavioral/003_eye_tracking_exp_2021_Nov_08_1002.csv',
                  'behavioral/004_eye_tracking_exp_2021_Nov_08_1130.csv',
                  'behavioral/005_eye_tracking_exp_2021_Nov_08_1304.csv',
                  'behavioral/006_eye_tracking_exp_2021_Nov_08_1505.csv',
                  'behavioral/007_eye_tracking_exp_2021_Nov_08_1616.csv',
                  'behavioral/008_eye_tracking_exp_2021_Nov_08_1735.csv',
                  'behavioral/009_eye_tracking_exp_2021_Nov_08_1913.csv',
                  'behavioral/010_eye_tracking_exp_2021_Nov_09_1137.csv',
                  'behavioral/011_eye_tracking_exp_2021_Nov_09_1400.csv',
                  'behavioral/012_eye_tracking_exp_2021_Nov_10_1011.csv',
                  'behavioral/013_eye_tracking_exp_2021_Nov_10_1137.csv',
                  'behavioral/014_eye_tracking_exp_2021_Nov_10_1340.csv',
                  'behavioral/015_eye_tracking_exp_2021_Nov_10_1439.csv')

bdata <- reduce(lapply(b_data_files, readData), rbind)
bdata <- bdata %>% mutate(blocktype = ifelse(is.na(trials.thisN), "Practice", "Experiment"),
                          tno = ifelse(is.na(trials.thisN), practice_trials.thisRepN,
                                       trials.thisN)) %>% filter(blocktype=="Experiment")

# Add target locations and distractor location
bdata <- bdata %>% 
  pivot_longer(cols = c(ori10, ori11, ori12, ori13, ori14, ori16, ori17, ori18, ori19, ori20),
               names_to = "loc", values_to = "ori") %>% group_by(tno, participant) %>% 
  mutate(tar1_pos = which(ori %in% c(12, -12, 168, -168))[1],
         tar2_pos = which(ori %in% c(12, -12, 168, -168))[2], 
         dist_pos = ifelse(is_empty(which(ori %in% c(270, 90))),
                           0 ,which(ori %in% c(270, 90)))) %>% spread(loc, ori) %>%
  mutate(dist_region = ifelse(dist_pos == 0, "Absent", 
                              ifelse(dist_freq=="freq_bottom", ifelse(dist_pos > 5,
                                                                      "Freq.", "Rare"),
                                     ifelse(dist_pos > 5, "Rare", "Freq."))),
         respon = factor(respon, levels=c("resp", "inhibit"), labels=c("Go", "No-go")))

subs <- unique(bdata$participant)

library(dplyr)
library(slider)  # for sliding window (install if needed)

# Step 1: Clean and add error
bdata_clean <- bdata %>%
  filter(response.corr==1, !is.na(response.rt))

# Step 2: Compute cumulative stats per participant
bdata_cum <- bdata_clean %>%
  arrange(participant, tno) %>%
  group_by(participant,dist_region) %>%
  mutate(
    cum_n = row_number(),
    cum_mean_rt = cummean(response.rt),
    cum_var_rt = cummean((response.rt - cum_mean_rt)^2),
    cum_sd_rt = sqrt(cum_var_rt)
  ) %>%
  ungroup()

# Step 3: Compute recent 3-trial moving averages per participant
bdata_cum <- bdata_cum %>%
  group_by(participant,dist_region) %>%
  arrange(tno) %>%
  mutate(
    mean_rt = slide_dbl(response.rt, mean, .before = 2, .complete = TRUE)
  ) %>%
  ungroup()


bdata_clean <- bdata %>%
  filter(!is.na(response.corr)) %>%
  mutate(error = 1 - response.corr)

# Step 2: Compute cumulative stats per participant
bdata_cum <- bdata_clean %>%
  arrange(participant, tno) %>%
  group_by(participant) %>%
  mutate(
    cum_n = row_number(),
    cum_mean_error = cummean(error),
    cum_var_error = cummean((error - cum_mean_error)^2),
    cum_sd_error = sqrt(cum_var_error),
  ) %>%
  ungroup()

# Step 3: Compute recent 3-trial moving averages per participant
bdata_cum <- bdata_cum %>%
  group_by(participant) %>%
  arrange(tno) %>%
  mutate(
    mean_error = slide_dbl(error, mean, .before = 2, .complete = TRUE)
  ) %>%
  ungroup()


# (a) mean_error > cum_mean_error + cum_sd_error
high_error_trials <- bdata_cum %>%
  filter(mean_error > cum_mean_error + cum_sd_error)
high_error_trials$type <- "high_error"

ave_error_trials <- bdata_cum %>%
  filter(mean_error <= cum_mean_error + cum_sd_error, mean_error >= cum_mean_error - cum_sd_error)
ave_error_trials$type <- "ave_error"

# (b) mean_error < cum_mean_error - cum_sd_error
low_error_trials <- bdata_cum %>%
  filter(mean_error < cum_mean_error - cum_sd_error)

# (c) mean_rt > cum_mean_rt + cum_sd_rt
high_rt_trials <- bdata_cum %>%
  filter(mean_rt > cum_mean_rt + cum_sd_rt)
high_rt_trials$type <- "high_rt"

# (d) mean_rt < cum_mean_rt - cum_sd_rt
low_rt_trials <- bdata_cum %>%
  filter(mean_rt < cum_mean_rt - cum_sd_rt)
low_rt_trials$type <- "low_rt"

ave_rt_trials <- bdata_cum %>%
  filter(mean_rt<= cum_mean_rt + cum_sd_rt, mean_rt >= cum_mean_rt - cum_sd_rt)
ave_rt_trials$type <- "ave_rt"

trial_rt <- rbind(high_rt_trials,ave_rt_trials,low_rt_trials)
trial_error <- rbind(high_error_trials,ave_error_trials)

dat_rt <- trial_rt %>%
  select(participant, tno, type)

dat_err <- trial_error %>%
  select(participant, tno, type)

write.csv(dat_rt, "dat_rt.csv", row.names = FALSE)
write.csv(dat_err, "dat_err.csv", row.names = FALSE)

# Function to compute dist_region proportions
compute_dist_region_proportion <- function(data, label) {
  data %>%
    count(dist_region) %>%
    mutate(
      trial_type = label,
      proportion = n / sum(n)
    ) %>%
    select(trial_type, dist_region, proportion)
}

# Apply to each trial type
prop_high_error <- compute_dist_region_proportion(high_error_trials, "high_error")
prop_low_error  <- compute_dist_region_proportion(low_error_trials,  "low_error")
prop_high_rt    <- compute_dist_region_proportion(high_rt_trials,    "high_rt")
prop_low_rt     <- compute_dist_region_proportion(low_rt_trials,     "low_rt")

# Combine all into one summary table
proportion_summary <- bind_rows(
  prop_high_error,
  prop_low_error,
  prop_high_rt,
  prop_low_rt
)



# ---- behavioral data analysis ----

rt_data <- bdata %>% group_by(dist_region, participant) %>% 
  filter(response.corr == 1, respon=="Go", response.rt > 0.2) %>% 
  summarize(rt=mean(response.rt)*1000) 

rt_data <- bdata %>%
  mutate(trial_bin = floor((tno - 1) / 5) + 1) %>%
  filter(response.corr == 1, respon=="Go", response.rt > 0.2) %>% 
  group_by(trial_bin, dist_region, respon, participant) %>%
  summarize(rt=mean(response.rt)*1000) %>%
  group_by(trial_bin, dist_region) %>%
  summarize(
    mean_rt = mean(rt, na.rm = TRUE),
    se_rt = sd(rt, na.rm = TRUE) / sqrt(n()),
    .groups = "drop"
  )

# Step 2: Plot with ggplot
p <- ggplot(rt_data, aes(x = trial_bin, y = mean_rt, color = dist_region, fill = dist_region)) +
  geom_line(size = 1) +
  geom_ribbon(aes(ymin = mean_rt - se_rt, ymax = mean_rt + se_rt), alpha = 0.2, color = NA) +
  labs(
    x = "Trial Bin (every 20 trials)",
    y = "Reaction Time (ms)",
    title = "Reaction Time Over Time by Condition",
    color = "Distractor Region",
    fill = "Distractor Region"
  ) +
  theme_minimal() +
  theme(strip.text = element_text(face = "bold"))


p
ggsave('p_rt_time.jpg', p, width = 15, height = 5, dpi = 600, units = "in", device='jpg') 










rt_data %>% summarize(mrt=mean(rt), se_rt=sd(rt)/sqrt(n()-1)) %>% 
  ggplot(aes(x=dist_region, y = mrt)) + 
  geom_bar(stat="identity", color="black", aes(fill=dist_region)) + 
  geom_errorbar(aes(ymin=mrt-se_rt, ymax=mrt+se_rt), width = 0.2) + theme_classic() + 
  labs(x="Distractor region", y="Reaction time (ms)")

rt_data %>% filter(dist_region!="Absent") %>%
  ezANOVA(dv=rt, wid=participant, within=dist_region)

err_data <-  bdata %>% group_by(dist_region, respon, participant)  %>% 
  summarize(err=1-mean(response.corr)) 

err_data <- bdata %>%
  mutate(trial_bin = floor((tno - 1) / 20) + 1) %>%  # Bin every 20 trials
  group_by(trial_bin, dist_region, respon, participant) %>%
  summarize(err = 1 - mean(response.corr, na.rm = TRUE), .groups = "drop")


err_data %>% summarize(merr=mean(err), se_err=sd(err)/sqrt(n()-1)) %>% 
  ggplot(aes(x=dist_region, y = merr)) + facet_grid(~respon) + 
  geom_bar(stat="identity", color="black", aes(fill=dist_region)) + 
  geom_errorbar(aes(ymin=merr-se_err, ymax=merr+se_err), width = 0.2) + theme_classic() + 
  labs(x="Distractor region", y="Error rate")

err_data %>% filter(dist_region!="Absent") %>%
  ezANOVA(dv=err, wid=participant, within=.(dist_region, respon))

library(dplyr)
library(ggplot2)

# Step 1: Bin and summarize with standard error
err_data <- bdata %>%
  mutate(trial_bin = floor((tno - 1) / 5) + 1) %>%
  group_by(trial_bin, dist_region, respon, participant) %>%
  summarize(err = 1 - mean(response.corr, na.rm = TRUE), .groups = "drop") %>%
  group_by(trial_bin, dist_region, respon) %>%
  summarize(
    mean_err = mean(err, na.rm = TRUE),
    se_err = sd(err, na.rm = TRUE) / sqrt(n()),
    .groups = "drop"
  )

# Step 2: Plot with ggplot
p <- ggplot(err_data, aes(x = trial_bin, y = mean_err, color = dist_region, fill = dist_region)) +
  geom_line(size = 1) +
  geom_ribbon(aes(ymin = mean_err - se_err, ymax = mean_err + se_err), alpha = 0.2, color = NA) +
  facet_wrap(~respon) +
  labs(
    x = "Trial Bin (every 20 trials)",
    y = "Error Rate",
    title = "Error Rate Over Time by Condition",
    color = "Distractor Region",
    fill = "Distractor Region"
  ) +
  theme_minimal() +
  theme(strip.text = element_text(face = "bold"))


p
ggsave('p_error_time.jpg', p, width = 15, height = 5, dpi = 600, units = "in", device='jpg') 






# ---- Process data ----

all_fixations <- data.frame()
all_saccades <- data.frame()

for (file in et_data_files) {
  
  et_data <- H5File$new(file, mode = "r")
  sub <- as.numeric(str_extract(basename(file), "^\\d{3}"))
  bdat <- filter(bdata, participant==sub)

  eye_data <- et_data[["data_collection/events/eyetracker/MonocularEyeSampleEvent"]][] 
  #blinks <- et_data[["data_collection/events/eyetracker/BlinkEndEvent"]][]
  
  # Extract messages and fixations
  messages <- et_data[["data_collection/events/experiment/MessageEvent"]][]
  fixations <- et_data[["data_collection/events/eyetracker/FixationEndEvent"]][]
  saccades <- et_data[["data_collection/events/eyetracker/SaccadeEndEvent"]][]
  fixations <- fixations %>% mutate(start_time=time - duration)
  saccades <- saccades %>% mutate(start_time=time - duration)  

  # Extract trial number, prime or probe trial and part of trial from messages
  messages <- messages %>% mutate(part = ifelse(str_detect(text,"Start of fixation"), "Fix",
                                                ifelse(str_detect(text,"Start of search"), "Search",
                                                       ifelse(str_detect(text,"End of search"), "End", "Other"))),
                                  tno = as.numeric(str_extract(text, " \\d{1,4}"))) 
  
  
   ####previously, below is running independent of pupilsize above
   # Find end of practice session
  firsttrials <- which(messages$tno == 0)
  if(max(firsttrials > 3)) {
    firstexptrial <- firsttrials[which(firsttrials > 3)][1]
    messages$blocktype <- "Experiment"
    messages[1:firstexptrial-1,]$blocktype <- "Practice"
  } else {
    firstexptrial <- 1
    messages$blocktype <- "Experiment"
  } 
  
  messages <- filter(messages, blocktype=="Experiment")
  
  trial_timing <- messages %>% select(part, tno,  time) %>% 
    spread(part, time)

  # Extract fixations and saccades from different parts of trials
  ftno <- rep(-1, nrow(fixations))
  fcat <- rep("Other", nrow(fixations))
  stno <- rep(-1, nrow(saccades))
  scat <- rep("Other", nrow(saccades))

  for(n in 1:dim(trial_timing)[1]) {
    tn <- trial_timing[n,]$tno
    fix_start_time <- filter(trial_timing, tno == tn)$Fix
    search_start_time <-  filter(trial_timing, tno == tn)$Search
    search_end_time <-  filter(trial_timing, tno == tn)$End
    fix_tid <- filter(fixations, start_time >= fix_start_time, start_time < search_start_time)$event_id
    sacc_tid <- filter(saccades, start_time >= fix_start_time, start_time < search_start_time)$event_id
    
    if(!is_empty(fix_tid)) {
      select <- fixations$event_id %in% fix_tid
      ftno[select] <- tn
      fcat[select] <- "Fix"
    }
    if(!is_empty(sacc_tid)) {
      select <- saccades$event_id %in% sacc_tid
      stno[select] <- tn
      scat[select] <- "Fix"
    }
    
    search_tid <- filter(fixations, start_time >= search_start_time, start_time <= search_end_time)$event_id
    if (!is_empty(search_tid)) {
      select <- fixations$event_id %in% search_tid
      ftno[select] <- tn
      fcat[select] <- "Search"
    }
    search_tid <- filter(saccades, start_time >= search_start_time, start_time <= search_end_time)$event_id
    if (!is_empty(search_tid)) {
      select <- saccades$event_id %in% search_tid
      stno[select] <- tn
      scat[select] <- "Search"
    }
  }
  
  fixations$tno <- ftno
  saccades$tno <- stno
  fixations$cat <- fcat
  saccades$cat <- scat

    
  tno <- -1 
  fix_count <- rep(-1, nrow(fixations)) 
  fix_c <- 1
  for(n in 1:dim(fixations)[1]) {
    if(ftno[n] > -1) {
      if(ftno[n] > tno) {
        tno <- ftno[n]
        fix_c <- 1
        fix_count[n] <- fix_c
      } else { 
        fix_c <- fix_c + 1
        fix_count[n] <- fix_c
      }
    }
  }
  
  fixations$fix_count <- fix_count
  
  tno <- -1 
  sacc_count <- rep(-1, nrow(saccades))
  sacc_c <- 1
  for(n in 1:dim(saccades)[1]) {
    if(stno[n] > -1) {
      if(stno[n] > tno) {
        tno <- stno[n]
        sacc_c <- 1
        sacc_count[n] <- sacc_c
      } else { 
        sacc_c <- sacc_c + 1
        sacc_count[n] <- sacc_c
      }
    }
  }
  
  saccades$sacc_count <- sacc_count
  
  fixations$fix_count <- fix_count
  
  tno <- -1 
  sacc_count <- rep(-1, nrow(saccades))
  sacc_c <- 1
  for(n in 1:dim(saccades)[1]) {
    if(stno[n] > -1) {
      if(stno[n] > tno) {
        tno <- stno[n]
        sacc_c <- 1
        sacc_count[n] <- sacc_c
      } else { 
        sacc_c <- sacc_c + 1
        sacc_count[n] <- sacc_c
      }
    }
  }
  
  fixations$participant <- sub
  saccades$participant <- sub
  
  fixations <- full_join(fixations, trial_timing %>% 
                           select(tno, fix_start_time = Fix, search_start_time = Search, 
                                  search_end_time = End), by=c("tno"))
  
  saccades <- full_join(saccades, trial_timing %>% 
                           select(tno, fix_start_time = Fix, search_start_time = Search, 
                                  search_end_time = End), by=c("tno"))
  
  
  
  
  fixations <- full_join(fixations, bdat, by=c("tno", "participant")) 
  saccades <-  full_join(saccades, bdat, by=c("tno", "participant")) 
  
  all_fixations <- rbind(all_fixations, fixations)
  all_saccades <- rbind(all_saccades, saccades)
  
  
 # pupil <- full_join(all_fixations, pupil_all_trials, by=c("tno", "participant")) 
  
  
  print(paste0('Finished ', sub))
  
}


# Step 1: Compute mean and standard error
pupil_avg <- pupil_all_trials %>%
  group_by(sample_index) %>%
  summarise(
    mean_pupil = mean(pupil_measure1, na.rm = TRUE),
    se_pupil = sd(pupil_measure1, na.rm = TRUE) / sqrt(n()),
    .groups = "drop"
  )
pupil_avg_limited <- pupil_avg %>% filter(sample_index <= 2499)
# Step 2: Plot with ribbon
p <- ggplot(pupil_avg_limited, aes(x = sample_index, y = mean_pupil)) +
  geom_ribbon(aes(ymin = mean_pupil - se_pupil, ymax = mean_pupil + se_pupil),
              fill = "lightblue", alpha = 0.4) +
  geom_line(color = "blue", size = 0.5) +
  labs(
    title = "Average Pupil Size Across All Trials",
    x = "Time (ms)",
    y = "Pupil Size"
  ) +
  theme_classic()

p
ggsave('p_average pupil size.jpg', p, width = 6, height = 4, dpi = 600, units = "in", device='jpg') 



# Step 3: Aggregate mean and SE across trials for each sample_index
pupil_avg <- pupil_all_trials %>%
  group_by(sample_index) %>%
  summarise(
    mean_pupil = mean(pupil_percent_change, na.rm = TRUE),
    se_pupil = sd(pupil_percent_change, na.rm = TRUE) / sqrt(n()),
    .groups = "drop"
  )
pupil_avg_limited <- pupil_avg %>% filter(sample_index <= 2499)
# Step 4: Plot
p <-ggplot(pupil_avg_limited, aes(x = sample_index, y = mean_pupil)) +
  geom_ribbon(aes(ymin = mean_pupil - se_pupil, ymax = mean_pupil + se_pupil),
              fill = "lightblue", alpha = 0.4) +
  geom_line(color = "blue", size = 0.5) +
  labs(
    title = "Pupil Size Percent Change Relative to Baseline",
    x = "Time (ms)",
    y = "Percent Change (%)"
  ) +
  theme_classic()
p
ggsave('p_average pupil size (percent change).jpg', p, width = 6, height = 4, dpi = 600, units = "in", device='jpg') 



#saveRDS(all_fixations, 'eye-tracking summary/fixation_summary.rds')
#saveRDS(all_saccades, 'eye-tracking summary/saccade_summary.rds')

# ---- Load processed data ----

all_fixations <- readRDS('eye-tracking summary/fixation_summary.rds')
all_saccades <- readRDS('eye-tracking summary/saccade_summary.rds')

# ---- Classify fixations ----
item_theta <- c(30, 60, 90, 120, 150, 210, 240, 270, 300, 330)*pi/180
item_x <- 6*cos(item_theta)
item_y <- 6*sin(item_theta)
all_fixations <- all_fixations %>% group_by(tno, participant) %>%
  mutate(tar1_X = item_x[tar1_pos], tar1_Y = item_y[tar1_pos], 
         tar1_dist = sqrt((tar1_X - average_gaze_x)^2+ 
                            (tar1_Y - average_gaze_y)^2),
         tar2_X = item_x[tar2_pos], tar2_Y = item_y[tar2_pos], 
         dist_X = ifelse(dist_pos > 0, item_x[dist_pos], NA), 
         dist_Y = ifelse(dist_pos > 0, item_y[dist_pos], NA),
         tar2_dist = sqrt((tar2_X - average_gaze_x)^2+ 
                            (tar2_Y - average_gaze_y)^2),
         fix_dist = sqrt(average_gaze_x^2+average_gaze_y^2),
         dist_dist = sqrt((dist_X - average_gaze_x)^2+ 
                            (dist_Y - average_gaze_y)^2),
         fix_type = ifelse((tar1_dist < 3 & !(!is.na(dist_dist) & tar1_dist > dist_dist)) |
                             (tar2_dist < 3 &!(!is.na(dist_dist) & tar2_dist > dist_dist)), "Target", 
                           ifelse(fix_dist < 3, "Fixation", 
                                  ifelse(!is.na(dist_dist) & dist_dist < 3, "Distractor", 
                                         "Other"))),
         tar_fixed = ifelse(fix_type != "Target", NA, ifelse(tar1_dist < tar2_dist, 1, 2)),
         fix_pattern = fix_pattern(tar_fixed[cat=="Search"]),
         respon = factor(respon, levels=c("resp", "inhibit"), labels=c("Go", "No-go")))

all_fixations$fix_pattern <-
  factor(all_fixations$fix_pattern, levels = 
           c("No fix." , "Single tar. fix.", "Both fix." , "Refixation"), 
         ordered = TRUE)

# ---- Overall search fixations figure ----
# Colors based on target 1
ggplot(filter(all_fixations, abs(average_gaze_x) < 10, abs(average_gaze_y) < 10, cat=="Search"),
       aes(x=average_gaze_x, y=average_gaze_y, color=factor(tar1_pos))) + geom_point(shape=3,
                                                                                     size=0.8) + 
  geom_path(data=circleFun(center=c(item_x[1],item_y[1]), r = 2), aes(x,y,  color="1")) +
  geom_path(data=circleFun(center=c(item_x[2],item_y[2]), r = 2), aes(x,y, color="2")) +
  geom_path(data=circleFun(center=c(item_x[3],item_y[3]), r = 2), aes(x,y, color="3")) +
  geom_path(data=circleFun(center=c(item_x[4],item_y[4]), r = 2), aes(x,y, color="4")) +
  geom_path(data=circleFun(center=c(item_x[5],item_y[5]), r = 2), aes(x,y, color="5")) +
  geom_path(data=circleFun(center=c(item_x[6],item_y[6]), r = 2), aes(x,y, color="6")) +
  geom_path(data=circleFun(center=c(item_x[7],item_y[7]), r = 2), aes(x,y, color="7")) +
  geom_path(data=circleFun(center=c(item_x[8],item_y[8]), r = 2), aes(x,y, color="8")) +
  geom_path(data=circleFun(center=c(item_x[9],item_y[9]), r = 2), aes(x,y, color="9")) +
  geom_path(data=circleFun(center=c(item_x[10],item_y[10]), r = 2), aes(x,y, color="10")) +
  geom_path(data=circleFun(center=c(0,0), r = 2), aes(x,y), color="Black") + 
  theme_classic() + facet_wrap(~participant)

# Colors based on target 2
ggplot(filter(all_fixations, abs(average_gaze_x) < 10, abs(average_gaze_y) < 10, cat=="Search"),
       aes(x=average_gaze_x, y=average_gaze_y, color=factor(tar2_pos))) + geom_point(shape=3,
                                                                                     size=0.8) + 
  geom_path(data=circleFun(center=c(item_x[1],item_y[1]), r = 2), aes(x,y,  color="1")) +
  geom_path(data=circleFun(center=c(item_x[2],item_y[2]), r = 2), aes(x,y, color="2")) +
  geom_path(data=circleFun(center=c(item_x[3],item_y[3]), r = 2), aes(x,y, color="3")) +
  geom_path(data=circleFun(center=c(item_x[4],item_y[4]), r = 2), aes(x,y, color="4")) +
  geom_path(data=circleFun(center=c(item_x[5],item_y[5]), r = 2), aes(x,y, color="5")) +
  geom_path(data=circleFun(center=c(item_x[6],item_y[6]), r = 2), aes(x,y, color="6")) +
  geom_path(data=circleFun(center=c(item_x[7],item_y[7]), r = 2), aes(x,y, color="7")) +
  geom_path(data=circleFun(center=c(item_x[8],item_y[8]), r = 2), aes(x,y, color="8")) +
  geom_path(data=circleFun(center=c(item_x[9],item_y[9]), r = 2), aes(x,y, color="9")) +
  geom_path(data=circleFun(center=c(item_x[10],item_y[10]), r = 2), aes(x,y, color="10")) +
  geom_path(data=circleFun(center=c(0,0), r = 2), aes(x,y), color="Black") + 
  theme_classic() + facet_wrap(~participant)


# ---- First saccade to target ----

# Find first target fixations
first_tar_fix <- filter(all_fixations, cat=="Search", fix_type=="Target") %>% 
  select(tno, fix_count, participant) %>% 
  group_by(tno, participant) %>% summarize(first_tar_fix = min(fix_count))

all_fixations <- full_join(all_fixations, first_tar_fix, 
                           by=c("tno", "participant"))

first_tar_fixed <- all_fixations %>% group_by(participant, tno) %>% 
  filter(fix_count == first_tar_fix) %>% summarize(first_tar_fixed = tar_fixed)

all_fixations <- full_join(all_fixations, first_tar_fixed, 
                           by=c("tno", "participant"))

both_tar_fixed <- all_fixations %>% group_by(tno, participant) %>% 
  filter(cat=="Search", fix_type=="Target", fix_count > first_tar_fix, 
         tar_fixed!=first_tar_fixed) %>% summarize(both_tar_fixed = min(fix_count))

all_fixations <- full_join(all_fixations, both_tar_fixed, 
                           by=c("tno", "participant"))

# Find first target fixation time
first_fix_time <- all_fixations %>% filter(fix_count==first_tar_fix) %>% 
  select(tno, participant, first_tar_fix, first_fix_time = start_time)

all_fixations <- full_join(all_fixations, first_fix_time %>% select(-first_tar_fix),
                          by=c("tno", "participant"))

all_saccades <- full_join(all_saccades, first_fix_time, 
                          by=c("tno", "participant"))

# Find both target fixation time

both_fix_time <- all_fixations %>% filter(fix_count==both_tar_fixed) %>% 
  select(tno, participant, both_tar_fixed, both_fix_time = start_time)

all_fixations <- full_join(all_fixations, both_fix_time %>% select(-both_tar_fixed),
                           by=c("tno", "participant"))

all_saccades <- full_join(all_saccades, both_fix_time, 
                          by=c("tno", "participant"))

# Find first saccade to target
first_tar_sacc <- all_saccades %>% filter(start_time < first_fix_time) %>% 
  group_by(tno, participant) %>% filter(start_time==max(start_time), cat=="Search") %>% 
  mutate(latency=(start_time - search_start_time)*1000)

pj = position_dodge(width = 0.4)
tar_sacc_lat <- first_tar_sacc %>% group_by(dist_region, respon, participant, tno) %>%
  filter(response.corr==1) %>% summarize(latency=mean(latency)) %>% summarize(latency=mean(latency))

tar_sacc_lat %>% 
  summarize(mlatency = mean(latency), se_lat=sd(latency)/(sqrt(n()-1))) %>%
  ggplot(aes(x=dist_region, y=mlatency, color=respon, group=respon)) + geom_point(position=pj, size=2) + 
  geom_errorbar(aes(ymin=mlatency-se_lat, ymax=mlatency+se_lat),width=0.4, position=pj) +
  geom_line(position=pj) + theme_classic() + 
  labs(x="Distractor region", y="Average search time (ms)")

tar_sacc_lat %>% ezANOVA(dv=latency, wid=participant,
                         within=.(dist_region, respon))

# ---- First saccade to distractor ----

# Find first distractor fixations
first_dist_fix <- filter(all_fixations, cat=="Search", fix_type=="Distractor") %>% 
  select(tno, fix_count, participant) %>% 
  group_by(tno, participant) %>% summarize(first_dist_fix = min(fix_count))

all_fixations <- full_join(all_fixations, first_dist_fix, 
                           by=c("tno", "participant"))

# Find first distractor fixation time
first_dist_fix_time <- all_fixations %>% filter(fix_count==first_dist_fix) %>% 
  select(tno, participant, first_dist_fix, first_dist_fix_time = start_time)

all_fixations <- full_join(all_fixations, first_dist_fix_time %>% select(-first_dist_fix),
                           by=c("tno", "participant"))

all_saccades <- full_join(all_saccades, first_dist_fix_time, 
                          by=c("tno", "participant"))

# Find first saccade to distractor

first_dist_sacc <- all_saccades %>% filter(start_time < first_dist_fix_time) %>% 
  group_by(tno, participant) %>% filter(start_time==max(start_time), cat=="Search") %>% 
  mutate(latency=(start_time - search_start_time)*1000)

pj = position_dodge(width = 0.4)
dist_sacc_lat <- first_dist_sacc %>% group_by(dist_region, respon, participant, tno) %>%
  filter(response.corr==1) %>% summarize(latency=mean(latency)) %>% summarize(latency=mean(latency))

dist_sacc_lat %>% 
  summarize(mlatency = mean(latency), se_lat=sd(latency)/(sqrt(n()-1))) %>%
  ggplot(aes(x=dist_region, y=mlatency, color=respon, group=respon)) + geom_point(position=pj, size=2) + 
  geom_errorbar(aes(ymin=mlatency-se_lat, ymax=mlatency+se_lat),width=0.4, position=pj) +
  geom_line(position=pj) + theme_classic() + 
  labs(x="Distractor region", y="Average search time (ms)")

tar_sacc_lat %>% ezANOVA(dv=latency, wid=participant,
                         within=.(dist_region, respon))


# ---- Plot first target fixation duration ----

pj = position_dodge(width = 0.4)
first_tar_fix_dur <- all_fixations %>% filter(fix_type=="Target") %>%
  filter(fix_count==first_tar_fix) %>% 
  group_by(dist_region, participant) %>% 
  filter(response.corr == 1) %>%
  summarize(dur=mean(duration)*1000) 

first_tar_fix_dur %>%
  summarize(mdur = mean(dur), se_dur=sd(dur)/sqrt(n()-1)) %>% 
  ggplot(aes(x = dist_region, y = mdur, group=1)) + geom_point(position=pj) + 
  geom_line(position=pj) + theme_classic() +
  geom_errorbar(aes(ymin=mdur - se_dur, ymax=mdur + se_dur), width=0.2, position=pj) +
  labs(x="Distractor region", y="First target fix. dur.")

first_tar_fix_dur %>% ezANOVA(dv=dur, wid=participant,
                              within=.(dist_region))

# ---- Plot total target fixation duration ----

tot_tar_fix_dur <- all_fixations %>% 
  filter(fix_type=="Target") %>%
  group_by(dist_region, participant, tno) %>% 
  filter(response.corr==1) %>%
  summarize(dur=sum(duration)*1000) %>% summarize(dur = mean(dur))

tot_tar_fix_dur %>% 
  summarize(mdur = mean(dur), se_dur=sd(dur)/sqrt(n()-1)) %>%
  ggplot(aes(x=dist_region, y=mdur, group=1)) + 
  geom_point(position=pj) + geom_line(position=pj) + theme_classic() +
  geom_errorbar(aes(ymin=mdur - se_dur, ymax=mdur + se_dur), width=0.2, position=pj) +
  labs(x="Distractor region", y="Total target fix. dur.")

tot_tar_fix_dur %>% ezANOVA(dv=dur, wid=participant,
                            within=.(dist_region))

# ---- Plot last target fixation duration ----

last_tar_fix_dur <- all_fixations %>% filter(fix_type=="Target") %>% 
  group_by(dist_region, participant, tno) %>% 
  filter(fix_count==max(fix_count)) %>% 
  filter(response.corr==1) %>% summarize(dur=mean(duration)*1000) %>% 
  summarize(dur = mean(dur))

pj = position_dodge(width = 0.4)
last_tar_fix_dur %>% summarize(mdur = mean(dur), se_dur=sd(dur)/sqrt(n()-1)) %>% 
  ggplot(aes(x=dist_region, y=mdur, group=1)) + geom_point(position=pj) + geom_line(position=pj) +
  theme_classic() +
  geom_errorbar(aes(ymin=mdur - se_dur, ymax=mdur + se_dur), width=0.2, position=pj) +
  labs(x="Distractor region", y="Final target fix. dur.")

last_tar_fix_dur %>% ezANOVA(dv=dur, wid=participant,
                             within=.(dist_region))

# ---- Plot target fixation to response duration ----

tar_fix_resp <- all_fixations %>% filter(fix_type=="Target") %>% 
  group_by(dist_region, participant, tno) %>% 
  filter(fix_count==max(fix_count), response.corr == 1) %>% 
  mutate(diff = (search_end_time - start_time)*1000) %>% 
  summarize(dur=mean(diff)) %>% summarize(dur = mean(dur))

pj = position_dodge(width = 0.4)
tar_fix_resp %>% 
  summarize(mdur = mean(dur), se_dur=sd(dur)/sqrt(n()-1)) %>% 
  ggplot(aes(x=dist_region, y=mdur, group=1)) + 
  geom_point(position=pj) + geom_line(position=pj) + theme_classic()  +
  geom_errorbar(aes(ymin=mdur - se_dur, ymax=mdur + se_dur), width=0.2, position=pj) +
  labs(x="Distractor region", y="Final target fix. to resp.")

tar_fix_resp %>% ezANOVA(dv=dur, wid=participant,
                             within=.(dist_region))

# ---- Plot proportion of first target fixations ----

first_fix_dat <- all_fixations %>% group_by(participant, tno) %>% 
  filter(cat=="Search", fix_type!="Fixation", 
         response.corr == 1) %>% filter(fix_count==min(fix_count)) %>% 
  group_by(dist_region, respon, participant) %>% 
  summarize(Target = mean(fix_type=="Target"), Distractor= mean(fix_type=="Distractor")) %>%
  gather(type, first_fix_prop, -c(dist_region, respon, participant))

pj = position_dodge(width = 0.6)
fig_first_fix <- first_fix_dat %>% filter(dist_region!="Absent") %>% group_by(dist_region, respon, type) %>%
  summarize(mfirst_fix_prop = mean(first_fix_prop), se_ffp = sd(first_fix_prop)/sqrt(n()-1)) %>% 
  ggplot(aes(x=dist_region, y=mfirst_fix_prop, color = respon , group = respon)) +
  geom_point(position = pj) + geom_line(position = pj) + theme_classic() + 
  geom_errorbar(aes(ymin=mfirst_fix_prop - se_ffp, 
                    ymax=mfirst_fix_prop + se_ffp), width=0.2, position = pj) +
  scale_color_grey(start=0.2, end=0.6) +
  facet_wrap(~type) + theme(strip.background = element_blank()) +
  labs(x="Distractor region", y="Proportion first fixation", color="Response")

ggsave("./figures/first_fix.png", fig_first_fix, width = 6.5, height = 3.2)

first_fix_dat_tar_jasp <- filter(first_fix_dat, dist_region!="Absent", type=="Target") %>% 
  unite(region_resp, dist_region,respon) %>% spread(region_resp, first_fix_prop) %>%
  select(-type)

write.csv(first_fix_dat_tar_jasp, './stats/first_fix_tar.csv')

first_fix_dat_dist_jasp <- filter(first_fix_dat, dist_region!="Absent", type=="Distractor") %>% 
  unite(region_resp, dist_region,respon) %>% spread(region_resp, first_fix_prop) %>%
  select(-type)

write.csv(first_fix_dat_dist_jasp, './stats/first_fix_dist.csv')

first_fix_dat %>% filter(type=="Target", dist_region!="Absent") %>% ezANOVA(dv=first_fix_prop, wid=participant,
                                                  within=.(dist_region, respon))

first_fix_dat %>% filter(type=="Distractor", dist_region!="Absent") %>% ezANOVA(dv=first_fix_prop, wid=participant,
                                                  within=.(dist_region, respon))

# ---- Bar plot of proportion of first target fixations ----

first_fix_dat_all <- all_fixations %>% group_by(participant, tno) %>% 
  filter(cat=="Search", fix_type!="Fixation", 
         response.corr == 1) %>% filter(fix_count==min(fix_count)) %>% 
  group_by(dist_region, respon, participant) 

first_fix_dat_all$fix_type = factor(first_fix_dat_all$fix_type, 
                                    levels = c("Distractor", "Target", "Other"),
                                    ordered = TRUE)

pj = position_dodge(width = 0.6)
fig_first_fix_bar <- first_fix_dat_all %>% filter(dist_region!="Absent") %>% 
  group_by(dist_region, respon, participant, tno) %>% summarize(fix_type=unique(fix_type)) %>%
  ggplot(aes(x=1, fill=fix_type, 
             y=(..count..)/tapply(..count..,..PANEL..,sum)[..PANEL..])) +
  geom_histogram(stat="count", color="black") + theme_classic() + 
  facet_grid(dist_region~respon) + theme(strip.background = element_blank()) + 
  labs(x="Distractor region", y="Proportion first fixation", fill="Fixated object") + 
  coord_flip() + scale_y_reverse(breaks=c(0,0.25,0.5,0.75,1), 
                                 labels=c("1","0.75","0.5","0.25","0")) + 
  scale_fill_grey() +
  theme(axis.text.y=element_blank(),  #remove y axis labels
        axis.ticks.y=element_blank(), 
        legend.position = "bottom")  #remove y axis ticks

ggsave("./figures/first_fix_bar.png", fig_first_fix_bar, width = 7.5, height = 3)

# ---- Plot target location effect ----

tar_loc_dat <- all_fixations %>% 
  mutate(tar1_region = ifelse(dist_freq=="freq_bottom", 
                              ifelse(tar1_pos > 5, "Frequent", "Rare"), 
                              ifelse(tar1_pos > 5, "Rare", "Frequent")), 
         tar2_region = ifelse(dist_freq=="freq_bottom", 
                              ifelse(tar2_pos > 5, "Frequent", "Rare"),
                              ifelse(tar2_pos > 5, "Rare", "Frequent")), 
         tar_regions = ifelse(tar1_region==tar2_region, tar1_region, 
                              "Freq./Rare"), 
         first_region_fixed = ifelse(first_tar_fixed==1, tar1_region, tar2_region)) %>% 
  group_by(participant, tno) 

tar_loc_dat$tar_regions <- factor(tar_loc_dat$tar_regions, levels=c("Frequent", 
                                   "Freq./Rare", "Rare"),
                                  labels=c("Freq. dist.", 
                                           "Freq./Rare dist.", "Rare dist."),
                                  ordered =TRUE)

tar_loc_rt_dat <- tar_loc_dat %>% 
  filter(response.corr == 1, 
         respon=="Go", dist_region=="Absent", !is.na(tar_regions)) %>% 
  group_by(tar_regions, respon, participant, tno) %>%
  summarize(rt=mean(response.rt)) %>%
  summarize(rt=mean(rt))

star_loc_rt_dat <- tar_loc_rt_dat %>% 
  summarize(mrt=mean(rt), se_rt=sd(rt)/sqrt(n()-1))

fig_tar_loc <- star_loc_rt_dat  %>% ggplot(aes(x=tar_regions, y=mrt)) + geom_point() + 
  geom_errorbar(aes(ymin=mrt-se_rt, ymax=mrt+se_rt),width=0.2) + theme_classic() +
  labs(x="Target regions", y="Mean reaction time") + coord_cartesian(ylim = c(0.85,1.37))

ggsave("./figures/tar_loc.png", fig_tar_loc, width = 4, height = 2.5)

tar_loc_rt_dat %>% ezANOVA(dv=rt, wid=participant, within=tar_regions)

tar_loc_rt_jasp <- tar_loc_rt_dat %>% spread(tar_regions, rt) %>% 
  ungroup() %>% select(-respon)

write.csv(tar_loc_rt_jasp, 'stats/tar_loc_rt.csv')

tar_loc_ffix_dat <- tar_loc_dat %>% 
  filter(cat=="Search", fix_type!="Fixation", response.corr == 1, 
         dist_region=="Absent", !is.na(tar_regions)) %>% 
  filter(fix_count==min(fix_count)) %>% 
  group_by(tar_regions, respon, participant) %>%
  summarize(Target = mean(fix_type=="Target")) 

star_loc_ffix_dat <- tar_loc_ffix_dat %>% summarize(m_ffix = mean(Target),
                                                    se_ffix=sd(Target)/sqrt(n()-1))

fig_tar_ffix <- star_loc_ffix_dat %>% ggplot(aes(x=tar_regions, y=m_ffix, 
                                                 color=respon, group=respon)) + 
  geom_point() + geom_line() + 
  geom_errorbar(aes(ymin=m_ffix-se_ffix, ymax=m_ffix+se_ffix),width=0.2) + theme_classic() +
  scale_color_grey(start=0.2, end=0.6) +
  labs(x="Target regions", y="Proportion first fix. on target", color = "Response")

tar_loc_ffix_dat %>% ezANOVA(dv=Target, wid=participant, within=.(tar_regions, respon))

ggsave("./figures/tar_ffix.png", fig_tar_ffix, width = 4, height = 2.5)

tar_loc_ffix_jasp <- tar_loc_ffix_dat %>% unite(region_resp, tar_regions, respon) %>%
  spread(region_resp, Target) 
  

write.csv(tar_loc_ffix_jasp, 'stats/tar_loc_ffix.csv')

tar_diff_rare_prop <- tar_loc_dat %>% 
  filter(response.corr == 1, dist_region=="Absent", 
         tar_regions=="Freq./Rare", !(fix_pattern %in% c("No fix.", "Single tar. fix."))) %>% 
  group_by(respon, participant, tno) %>% summarize(frf = unique(first_region_fixed)) %>% 
  summarize(tar_rare_prop=mean(frf=="Rare"))

tar_diff_rare_prop %>% summarize(mtrp=mean(tar_rare_prop))
t.test(filter(tar_diff_rare_prop, respon=="Go")$tar_rare_prop, mu=0.5)
t.test(filter(tar_diff_rare_prop, respon=="No-go")$tar_rare_prop, mu=0.5)

# ---- Plot first target saccade latency on only trials with first fixation- on target ----

first_search_fix <- all_fixations %>% group_by(participant, tno) %>% 
  filter(cat=="Search") %>% summarize(first_search_fix = min(fix_count))

first_tar_sacc_lat <- full_join(first_tar_sacc, first_search_fix) %>%
  group_by(dist_region, participant, tno) %>% filter(response.corr == 1, latency > 50, 
                                                     latency < 500,
                                                     first_tar_fix==first_search_fix) %>%
  summarize(latency=mean(latency)) %>% summarize(latency=mean(latency))

first_dist_sacc_lat <- full_join(first_dist_sacc, first_search_fix) %>%
  group_by(dist_region, participant, tno) %>% filter(response.corr == 1, latency > 50, 
                                                     latency < 500,
                                                     first_dist_fix==first_search_fix) %>%
  summarize(latency=mean(latency)) %>% summarize(latency=mean(latency))

goodsubs <- intersect(intersect(filter(first_tar_sacc_lat, dist_region=="Absent")$participant,
                               filter(first_tar_sacc_lat, dist_region=="Freq.")$participant),
                      filter(first_tar_sacc_lat, dist_region=="Rare")$participant)

first_tar_sacc_lat$type <- "Target"
first_dist_sacc_lat$type <- "Distractor"
first_sacc_lat <- rbind(filter(first_tar_sacc_lat, participant %in% goodsubs),
                        filter(first_dist_sacc_lat, participant %in% goodsubs))

sacc_lat_fig <- first_sacc_lat %>% group_by(type, dist_region) %>%
  summarize(mlatency = mean(latency), se_lat=sd(latency)/(sqrt(n()-1))) %>%
  ggplot(aes(x=dist_region, y=mlatency, color=type, group=type)) + geom_point(position=pj, size=2) + 
  geom_errorbar(aes(ymin=mlatency-se_lat, ymax=mlatency+se_lat),width=0.4, position=pj) +
  geom_line(position=pj) +  theme_classic() + scale_color_grey(start=0.4, end=0.6) +
  labs(x="Distractor region", y="Saccadic latency (ms)")

ggsave("figures/sacc_lat.png", sacc_lat_fig, width = 4, height = 2.5)

first_sacc_lat %>% filter(type=="Distractor") %>% 
  ezANOVA(dv=latency, wid=participant, within=.(dist_region))

write.csv(first_sacc_lat %>% filter(type=="Distractor")  %>% 
            select(dist_region, latency, participant) %>% spread(dist_region, latency),
          "stats/dist_sacc_lat.csv")

first_sacc_lat %>% filter(type=="Target") %>% 
  ezANOVA(dv=latency, wid=participant, within=.(dist_region))

write.csv(first_sacc_lat %>% filter(type=="Target")  %>% 
            select(dist_region, latency, participant) %>% spread(dist_region, latency),
          "stats/tar_sacc_lat.csv")


mfirst_sacc_lat <- first_sacc_lat %>% 
  group_by(type,participant) %>% summarize(latency=mean(latency)) 

t.test(filter(mfirst_sacc_lat, type=="Target")$latency, 
       filter(mfirst_sacc_lat, type=="Distractor")$latency, paired = TRUE)

# ---- Classify distractor fixations ----

fig_fix_pattern <- all_fixations %>% group_by(respon, participant, tno) %>%
    filter(!is.na(respon)) %>% summarize(fix_pattern=unique(fix_pattern)) %>%
    ggplot(aes(x=1, fill=fix_pattern, y=(..count..)/tapply(..count..,..PANEL..,sum)[..PANEL..])) +
    geom_histogram(stat="count", color="black") + facet_grid(respon~.) + theme_classic() +
    labs(x="Response", y="Proportion of trials", fill = "Fix. pattern") + 
    coord_flip() + scale_y_reverse(breaks=c(0,0.25,0.5,0.75,1), 
                                   labels=c("1","0.75","0.5","0.25","0")) + 
    scale_fill_grey() + 
    theme(axis.text.y=element_blank(),  #remove y axis labels
        axis.ticks.y=element_blank())  #remove y axis ticks

ggsave("./figures/fix_pattern.png", fig_fix_pattern, width = 6, height = 2)

dist_fixations <- all_fixations %>% mutate(dfix_type = 
                           ifelse(cat=="Search" & fix_type=="Distractor",
                                  ifelse(is.na(first_tar_fix) | fix_count < first_tar_fix, "Before", 
                                                  ifelse(is.na(both_tar_fixed) | fix_count < both_tar_fixed, 
                                                               "Between", "After")), NA)) 

# Distractor fixation counts

dist_fix_counts <- filter(dist_fixations, cat=="Search", response.corr==1, !is.na(both_tar_fixed)) %>% 
  group_by(dist_region, respon, participant, tno) %>% 
  filter(dist_region!="Absent", response.corr == 1) %>% 
  summarize(before_count = sum(dfix_type=="Before", na.rm=T), 
            between_count = sum(dfix_type=="Between", na.rm=T), 
            after_count = sum(dfix_type=="After", na.rm=T)) 

sdist_fix_count <- dist_fix_counts %>% summarize(before_count = mean(before_count), between_count = mean(between_count), after_count = mean(after_count)) 
ssdist_fix_count <- sdist_fix_count %>% summarize(m_before = mean(before_count), 
                                                  m_between = mean(between_count), 
                                                  m_after = mean(after_count), 
                                                  se_before = sd(before_count)/sqrt(n()-1),
                                                  se_between = sd(between_count)/sqrt(n()-1),
                                                  se_after = sd(after_count)/sqrt(n()-1))

sdist_fix_count %>% ezANOVA(dv=before_count, wid=participant, within=.(dist_region, respon))
sdist_fix_count %>% ezANOVA(dv=between_count, wid=participant, within=.(dist_region, respon))
sdist_fix_count %>% ezANOVA(dv=after_count, wid=participant, within=.(dist_region, respon))

ssdist_fix_count %>% pivot_longer(cols = c(m_before, m_between, m_after, 
                                           se_before, se_between, se_after),
                                  names_to=c("stat_type", "fix_type"), names_sep='_') %>%
  spread(stat_type, value) %>%
  ggplot(aes(x=dist_region, y=m, color=respon,
             group=respon)) + 
  geom_point() + geom_errorbar(aes(ymin=m-se,ymax=m+se), width=0.3) + 
  geom_line() + theme_bw() + facet_wrap(~fix_type) + 
  labs(x="Distractor region", y = "Average number of distractor fixations", color="Response")

# Distractor fixation proportions

sdist_fix_prop <- filter(dist_fixations, cat=="Search", response.corr==1, !is.na(both_tar_fixed)) %>% 
  group_by(dist_region, respon, participant, tno) %>% filter(dist_region!="Absent") %>% 
  summarize(before_count = sum(dfix_type=="Before", na.rm=T)>0, 
            between_count = sum(dfix_type=="Between", na.rm=T)>0, 
            after_count = sum(dfix_type=="After", na.rm=T)>0) %>%
  summarize(before_prop = mean(before_count), after_prop = mean(after_count), 
            between_prop = mean(between_count))

fix_prop_before_jasp <- sdist_fix_prop %>% 
  select(-c(after_prop, between_prop)) %>%
  unite(region_resp, dist_region, respon) %>% 
  spread(region_resp, before_prop)

write.csv(fix_prop_before_jasp, './stats/before_prop.csv')

fix_prop_between_jasp <- sdist_fix_prop %>% 
  select(-c(before_prop, after_prop)) %>%
  unite(region_resp, dist_region, respon) %>% 
  spread(region_resp, between_prop)

write.csv(fix_prop_between_jasp, './stats/between_prop.csv')

fix_prop_after_jasp <- sdist_fix_prop %>% 
  select(-c(before_prop, between_prop)) %>%
  unite(region_resp, dist_region, respon) %>% 
  spread(region_resp, after_prop)

write.csv(fix_prop_after_jasp, './stats/after_prop.csv')

sdist_fix_prop %>% ezANOVA(dv=before_prop, wid=participant, within=.(dist_region, respon))
sdist_fix_prop %>% ezANOVA(dv=between_prop, wid=participant, within=.(dist_region, respon))
sdist_fix_prop %>% ezANOVA(dv=after_prop, wid=participant, within=.(dist_region, respon))

ssdist_fix_prop <- sdist_fix_prop %>% summarize(m_before = mean(before_prop), 
                                                  m_between = mean(between_prop), 
                                                  m_after = mean(after_prop), 
                                                  se_before = sd(before_prop)/sqrt(n()-1),
                                                  se_between = sd(between_prop)/sqrt(n()-1),
                                                  se_after = sd(after_prop)/sqrt(n()-1))

fix_prop_spread <- ssdist_fix_prop %>% 
  pivot_longer(cols = c(m_before, m_between, m_after, 
                        se_before, se_between, se_after),
               names_to=c("stat_type", "fix_type"), names_sep='_') %>%
  spread(stat_type, value)

fix_prop_spread$fix_type <- factor(fix_prop_spread$fix_type, 
                                   levels = c("before", "between", "after"),
                                   labels = c("Before", "Between", "After"),
                                   ordered = TRUE)

fig_fix_prop <- fix_prop_spread %>%
  ggplot(aes(x=dist_region, y=m, color=respon,
             group=respon)) + 
  geom_point() + geom_errorbar(aes(ymin=m-se,ymax=m+se), width=0.3) + 
  geom_line() + theme_classic() + facet_wrap(~fix_type) + 
  theme(strip.background = element_blank()) + scale_color_grey(start=0.2, end=0.6) +
  labs(x="Distractor region", y = "Prop. of distractor fixations", color="Response")

ggsave('./figures/fix_prop.png', fig_fix_prop, width = 6.5, height=2.8)

# ---- Distractor fixation durations sum ----

sdist_fix_dur <- filter(dist_fixations, cat=="Search",  fix_type=="Distractor", response.corr==1, !is.na(both_tar_fixed)) %>% 
  group_by(dist_region, dfix_type, respon, participant, tno) %>% summarize(dur = sum(duration)*1000) %>% 
  summarize(dur = mean(dur)) %>% filter(dfix_type!="Between") %>% spread(dfix_type, dur)

missing_data_subs <- union(unique(filter(sdist_fix_dur, is.na(After))$participant), 
                          unique(filter(sdist_fix_dur, is.na(Before))$participant))

sdist_fix_dur <- filter(sdist_fix_dur, !(participant %in% missing_data_subs)) %>%
  gather(type, dur, -c(dist_region, respon, participant))

sdist_fix_dur %>% ezANOVA(dv=dur, wid=participant, within=.(dist_region, respon, type))

ssdist_fix_dur <- sdist_fix_dur %>% group_by(dist_region, respon, type) %>%
  summarize(mdur = mean(dur),  se_dur = sd(dur)/sqrt(n()-1))

ssdist_fix_dur$type <- factor(ssdist_fix_dur$type,
                              levels=c("Before", "After"),
                              ordered=TRUE)

fig_fix_dur <- ssdist_fix_dur %>%
  ggplot(aes(x=dist_region, y=mdur, color=respon,
             group=respon)) + 
  geom_point() + geom_errorbar(aes(ymin=mdur-se_dur,ymax=mdur+se_dur), width=0.3) + 
  geom_line() + theme_classic() + facet_wrap(~type) + scale_color_grey(start=0.2, end=0.6) +
  labs(x="Distractor region", y = "Distractor fixation duration (ms)", color="Response") +
  theme(strip.background = element_blank())

ggsave('./figures/fix_dur.png', fig_fix_dur, width = 5, height=2.8)

dist_fix_dur_jasp <- sdist_fix_dur %>% unite(region_respon_type,
                                             dist_region, respon, type) %>%
  spread(region_respon_type, dur)

write.csv(dist_fix_dur_jasp, "./stats/dist_fix_dur.csv")

# ---- Distractor fixation durations mean ----

sdist_fix_dur_mean <- filter(dist_fixations, cat=="Search",  fix_type=="Distractor", response.corr==1, !is.na(both_tar_fixed)) %>% 
  group_by(dist_region, dfix_type, respon, participant, tno) %>% summarize(dur = mean(duration)*1000) %>% 
  summarize(dur = mean(dur)) %>% filter(dfix_type!="Between") %>% spread(dfix_type, dur)

missing_data_subs <- union(unique(filter(sdist_fix_dur_mean, is.na(After))$participant), 
                           unique(filter(sdist_fix_dur_mean, is.na(Before))$participant))

sdist_fix_dur_mean <- filter(sdist_fix_dur_mean, !(participant %in% missing_data_subs)) %>%
  gather(type, dur, -c(dist_region, respon, participant))

sdist_fix_dur_mean %>% ezANOVA(dv=dur, wid=participant, within=.(dist_region, respon, type))

ssdist_fix_dur_mean <- sdist_fix_dur_mean %>% group_by(dist_region, respon, type) %>%
  summarize(mdur = mean(dur),  se_dur = sd(dur)/sqrt(n()-1))

ssdist_fix_dur_mean$type <- factor(ssdist_fix_dur_mean$type,
                              levels=c("Before", "After"),
                              ordered=TRUE)

fig_fix_dur_mean <- ssdist_fix_dur_mean %>%
  ggplot(aes(x=dist_region, y=mdur, color=respon,
             group=respon)) + 
  geom_point() + geom_errorbar(aes(ymin=mdur-se_dur,ymax=mdur+se_dur), width=0.3) + 
  geom_line() + theme_classic() + facet_wrap(~type) + 
  labs(x="Distractor region", y = "Distractor fixation duration (ms)", color="Response") +
  theme(strip.background = element_blank())

ggsave('./figures/fix_dur_mean.png', fig_fix_dur_mean, width = 5, height=2.8)

dist_fix_dur_mean_jasp <- sdist_fix_dur_mean %>% unite(region_respon_type,
                                             dist_region, respon, type) %>%
  spread(region_respon_type, dur)

write.csv(dist_fix_dur_mean_jasp, "./stats/dist_fix_dur_mean.csv")

# ---- Distractor fixation durations first ----

sdist_fix_dur_first <- filter(dist_fixations, cat=="Search",  fix_type=="Distractor", response.corr==1, !is.na(both_tar_fixed)) %>% 
  group_by(dist_region, dfix_type, respon, participant, tno) %>% filter(fix_count==min(fix_count))%>% 
  summarize(dur = sum(duration)*1000) %>% summarize(dur = mean(dur)) %>% 
  filter(dfix_type!="Between") %>% spread(dfix_type, dur)

missing_data_subs <- union(unique(filter(sdist_fix_dur_first, is.na(After))$participant), 
                           unique(filter(sdist_fix_dur_first, is.na(Before))$participant))

sdist_fix_dur_first <- filter(sdist_fix_dur_first, !(participant %in% missing_data_subs)) %>%
  gather(type, dur, -c(dist_region, respon, participant))

sdist_fix_dur_first %>% ezANOVA(dv=dur, wid=participant, within=.(dist_region, respon, type))

ssdist_fix_dur_first <- sdist_fix_dur_first %>% group_by(dist_region, respon, type) %>%
  summarize(mdur = mean(dur),  se_dur = sd(dur)/sqrt(n()-1))

ssdist_fix_dur_first$type <- factor(ssdist_fix_dur_first$type,
                                   levels=c("Before", "After"),
                                   ordered=TRUE)

dist_fix_dur_fig <- ssdist_fix_dur_first %>%
  ggplot(aes(x=dist_region, y=mdur, color=respon,
             group=respon)) + 
  geom_point() + geom_errorbar(aes(ymin=mdur-se_dur,ymax=mdur+se_dur), width=0.3) + 
  geom_line() + theme_classic() + facet_wrap(~type) + scale_color_grey(start=0.2, end=0.6) +
  labs(x="Distractor region", y = "Distractor fix. dur. (ms)", color="Response") +
  theme(strip.background = element_blank()) + lims(y=c(160,330))

# ggsave('./figures/fix_dur_first.png', dist_fix_dur_fig, width = 5, height=2.8)

dist_fix_dur_first_jasp <- sdist_fix_dur_first %>% unite(region_respon_type,
                                                       dist_region, respon, type) %>%
  spread(region_respon_type, dur)

write.csv(dist_fix_dur_first_jasp, "./stats/dist_fix_dur_first.csv")

# ---- Target fixation durations first vs. second ----

first_tar_fix_dur <- all_fixations %>% filter(fix_type=="Target") %>%
  filter(fix_count==first_tar_fix) %>% 
  group_by(dist_region, respon, participant) %>% 
  filter(response.corr == 1) %>%
  summarize(dur=mean(duration)*1000) 

second_tar_fix_dur <- all_fixations %>% filter(fix_type=="Target") %>%
  filter(fix_count==both_tar_fixed) %>% 
  group_by(dist_region, respon, participant) %>% 
  filter(response.corr == 1) %>%
  summarize(dur=mean(duration)*1000) 

first_tar_fix_dur$tar_fixed <- "First"
second_tar_fix_dur$tar_fixed <- "Second"
both_tar_fix_dur <- rbind(first_tar_fix_dur, second_tar_fix_dur)

pj = position_dodge(width = 0.4)
tar_fix_dur_fig <- both_tar_fix_dur %>% group_by(dist_region, respon, tar_fixed) %>% 
  summarize(mdur = mean(dur), se_dur=sd(dur)/sqrt(n()-1)) %>% 
  ggplot(aes(x = dist_region, y = mdur, color=respon, group=respon)) + geom_point(position=pj) + 
  geom_line(position=pj) + theme_classic() + facet_grid(~tar_fixed) +
  geom_errorbar(aes(ymin=mdur - se_dur, ymax=mdur + se_dur), width=0.2, position=pj) +
  labs(x="Distractor region", y="Target fix. dur.") +
  theme(strip.background = element_blank()) + scale_color_grey(start=0.2, end=0.6) + 
  lims(y=c(160,330))

fix_dur_fig <- plot_grid(dist_fix_dur_fig, tar_fix_dur_fig, nrow = 2, ncol=1, 
                         labels=c("A","B"))

ggsave("figures/fix_dur.png", fix_dur_fig, width=5,height=5)

write.csv(both_tar_fix_dur %>% unite(resp_distreg_tf, respon, dist_region, tar_fixed) %>% 
            spread(resp_distreg_tf, dur) , "stats/tar_fix_dur.csv")

both_tar_fix_dur %>% ezANOVA(dv=dur, wid=participant,
                              within=.(dist_region))

all_dur <- rbind(sdist_fix_dur_first %>% group_by(type, participant) %>% summarize(dur=mean(dur)),
      both_tar_fix_dur %>% group_by(type = tar_fixed, participant) %>%
        filter(participant %in% sdist_fix_dur_first$participant) %>%
        summarize(dur=mean(dur)))

all_dur %>% ezANOVA(dv=dur, wid=participant,
            within=.(type))

write.csv(all_dur %>% spread(type, dur), "stats/all_dur.csv")

t.test(filter(all_dur, type=="First")$dur, filter(all_dur, type=="Before")$dur, paired = TRUE)
t.test(filter(all_dur, type=="Second")$dur, filter(all_dur, type=="After")$dur, paired = TRUE)

# ---- Repeated distractor fixations -----

srep_dist_fix_prop <- filter(dist_fixations, cat=="Search", response.corr==1, !is.na(both_tar_fixed)) %>% 
  group_by(dist_region, respon, participant, tno) %>% filter(dist_region!="Absent") %>% 
  summarize(before_fix = sum(dfix_type=="Before", na.rm=T)>0, 
            between_fix = sum(dfix_type=="Between", na.rm=T)>0, 
            after_fix = sum(dfix_type=="After", na.rm=T)>0) %>% 
  filter(between_fix==0) %>%
  group_by(before_fix, dist_region, respon, participant) %>%
  summarize(between_prop=mean(between_fix), after_prop=mean(after_fix)) 

good_subs <- intersect(unique(filter(srep_dist_fix_prop, before_fix==TRUE, dist_region=="Rare",respon=="No-go"))$participant,
                       unique(filter(srep_dist_fix_prop, before_fix==TRUE, dist_region=="Rare",respon=="Go"))$participant)

srep_dist_fix_prop <- filter(srep_dist_fix_prop, participant %in% good_subs)

srep_dist_fix_prop %>% ezANOVA(dv=after_prop, wid=participant, within=.(before_fix, dist_region, respon))

srep_dist_fix_prop_jasp <- srep_dist_fix_prop %>% select(-between_prop) %>% 
  unite(bf_resp_dr, before_fix, respon, dist_region) %>% 
  spread(bf_resp_dr, after_prop) 

write.csv(srep_dist_fix_prop_jasp, "stats/rep_dist_fix.csv")

ssrep_dist_fix_prop <- srep_dist_fix_prop %>% summarize(m_between = mean(between_prop), 
                                                        se_between = sd(between_prop)/sqrt(n()-1),
                                                        m_after = mean(after_prop), 
                                                        se_after = sd(after_prop)/sqrt(n()-1))

ssrep_dist_fix_prop$before_fix <- factor(ssrep_dist_fix_prop$before_fix,
                                         levels=c(T, F), labels=c("Fix.", "No fix."))

fig_dist_fix_after <- ssrep_dist_fix_prop %>%
  ggplot(aes(x=dist_region, y=m_after, color=respon, shape=before_fix, linetype=before_fix,
             group=interaction(respon, before_fix))) + 
  geom_point() + geom_errorbar(aes(ymin=m_after-se_after,ymax=m_after+se_after), width=0.3) + 
  geom_line() + theme_classic()  + scale_color_grey(start=0.2, end=0.6) +
  labs(x="Distractor region", y = "Prop. of post-target distractor fixations", color="Response", 
       shape="Pre-target", linetype="Pre-target")

ggsave('./figures/dist_fix_after.png', fig_dist_fix_after, width=4, height=3)

# ---- Time from start of trial until first target fixation ----

# Find time of first target fixation
first_tar_fix <- filter(all_fixations, fix_type=="Target", cat=="Search") %>% 
  select(tno, fix_count, participant) %>% 
  group_by(tno, participant) %>% summarize(first_tar_fix_no = min(fix_count))

all_fixations_split <- full_join(all_fixations, first_tar_fix, 
                              by=c("tno", "participant"))

first_tar_fix_time <- all_fixations_split %>% filter(fix_count==first_tar_fix_no) %>% 
  select(tno, participant, first_tar_fix_no, first_tar_fix_id = tar_fixed, 
         first_tar_fix_time = start_time)

all_fixations_split <- full_join(all_fixations_split, first_tar_fix_time)  %>%
  mutate(first_tar_rt = first_tar_fix_time - search_start_time) 

# ---- Time from first until second target fixation ----

# Find time of second target fixation
second_tar_fix <- filter(all_fixations_split, fix_type=="Target", 
                         tar_fixed!=first_tar_fix_id) %>% 
  select(tno, fix_count, participant) %>% 
  group_by(tno, participant) %>% summarize(second_tar_fix_no = min(fix_count))

all_fixations_split <- full_join(all_fixations_split, second_tar_fix, 
                           by=c("tno", "participant")) %>% 
  group_by(tno, participant) %>% mutate(tot_fix_no = max(fix_count))

second_tar_fix_time <- all_fixations_split %>% filter(fix_count==second_tar_fix_no) %>% 
  select(tno, participant, second_tar_fix_no, second_tar_fix_id = tar_fixed, 
         second_tar_fix_time = start_time)

all_fixations_split <- full_join(all_fixations_split, second_tar_fix_time) %>%
  mutate(between_tar_rt = second_tar_fix_time - first_tar_fix_time, 
         after_tar_rt = search_end_time - second_tar_fix_time,
         between_tar_fix_no = second_tar_fix_no - first_tar_fix,
         after_tar_fix_no = tot_fix_no - second_tar_fix_no)

split_rts <- all_fixations_split %>% filter(!is.na(second_tar_fix_id), 
                                            response.corr == 1) %>% 
  group_by(dist_region, respon, participant, tno) %>%
  summarize(f_rt=mean(first_tar_rt), b_rt=mean(between_tar_rt), 
            a_rt=mean(after_tar_rt)) %>% 
  summarize(f_rt=mean(f_rt), b_rt=mean(b_rt), a_rt=mean(a_rt))

first_int_rt <- split_rts %>% select(-c(b_rt,a_rt)) %>% spread(dist_region, f_rt) %>%
  mutate(int=(Freq. + Rare)/2-Absent, fint=Freq. - Absent, rint = Rare - Absent, 
         pc = Rare - Freq.) 

between_int_rt <- split_rts %>% select(-c(f_rt,a_rt)) %>% spread(dist_region, b_rt) %>%
  mutate(int=(Freq. + Rare)/2-Absent, fint=Freq. - Absent, rint = Rare - Absent, 
         pc = Rare - Freq.) 

after_int_rt <- split_rts %>% select(-c(b_rt,f_rt)) %>% spread(dist_region, a_rt) %>%
  mutate(int=(Freq. + Rare)/2-Absent, fint=Freq. - Absent, rint = Rare - Absent, 
         pc = Rare - Freq.) 

split_fix_count <- all_fixations_split %>% filter(!is.na(second_tar_fix_id), 
                                                  response.corr == 1) %>% 
  group_by(dist_region, respon, participant, tno) %>%
  summarize(f_count=mean(first_tar_fix), b_count=mean(between_tar_fix_no), 
            a_count=mean(after_tar_fix_no)) %>% 
  summarize(f_count=mean(f_count), b_count=mean(b_count), a_count=mean(a_count))

first_int_count <- split_fix_count %>% select(-c(b_count,a_count)) %>%
  spread(dist_region, f_count) %>% mutate(int=(Freq. + Rare)/2-Absent, 
                                          fint=Freq. - Absent, rint = Rare - Absent, 
         pc = Rare - Freq.) 

between_int_count <- split_fix_count %>% select(-c(f_count,a_count)) %>%
  spread(dist_region, b_count) %>% mutate(int=(Freq. + Rare)/2-Absent, 
                                          fint=Freq. - Absent, rint = Rare - Absent, 
                                          pc = Rare - Freq.) 

after_int_count <- split_fix_count %>% select(-c(b_count,f_count)) %>%
  spread(dist_region, a_count) %>% mutate(int=(Freq. + Rare)/2-Absent, 
                                          fint=Freq. - Absent, rint = Rare - Absent, 
                                          pc = Rare - Freq.) 
